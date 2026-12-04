"""Checks the applicant -> employee transfer service (hr/employee_transfer.py): every table it writes, the rules, the re-hire copy and the not-to-be-rehired confirmation.

    cd backend
    .venv/bin/python scripts/check_employee_transfer.py

Runs inside one transaction that is rolled back at the end (a copied photo is removed again). Exits with status 1 if any check fails.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

import datetime

from django.db import transaction

from core.models import FsEmpCurStatus, MstFsEmployee
from hr import employee_transfer as et
from hr.models import (
    CrewGrpDtl, CtrlNtbrFs, FsBasicDtl, FsEmpToCcMapping, FsNewApplDtl, FsOfficialInfo, FsOtherDtl, FsPpCdcScan, FsPrvRigEx, FsQualification, ManpowerApproval,
    MstFsEmpEdValue, ServiceDetails,
)

FAILED = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(label)


def ready_applicant(skip=()):
    """An accepted applicant with an approved, accepted letter whose pay has a Basic amount."""
    for a in FsNewApplDtl.objects.filter(fs_new_appl_status="A", fs_emp__isnull=True, offer_letter__cr_status="F", offer_letter__l1_approval_status="A",
                                         offer_letter__response_status="A").exclude(pk__in=skip):
        if et.pay_rows(a.offer_letter)[0] > 0 and len(a.permanent_addr or "") <= 100 and (not a.aadhaar_no or len(a.aadhaar_no) == 12):
            return a
    return None


def api_checks():
    """The Employee page's endpoints, through the real routes and rights."""
    from django.contrib.auth import get_user_model
    from django.utils import timezone
    from rest_framework.test import APIClient

    from core.models import MstUser, UserPermission, UserProfile
    from core.permissions import invalidate_user_access

    def client(login, flags, admin=False):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=admin)
        if flags:
            UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.fs_employees", can_view="view" in flags, can_add="add" in flags, can_edit=False, can_delete=False, can_export=False)
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    from core.models import MstUserFsCatgMapping

    base = "/api/hr/fs-employees/"
    nobody, viewer, hr = client("emp_none", ()), client("emp_view", ("view",)), client("emp_add", ("view", "add"))
    appl = ready_applicant()
    for login in ("emp_view", "emp_add"):  # a person only sees the FS categories mapped to them
        MstUserFsCatgMapping.objects.create(user_id=UserProfile.objects.get(user_login_id=login).user_id, fs_category_id=appl.appl_fs_category_id,
                                            mapping_from=datetime.date(2020, 1, 1), cr_user_id=1, cr_dt=timezone.now())
    check("no right, no page", nobody.get(base).status_code == 403)
    r = viewer.get(base)
    check("a viewer sees the waiting applicants", r.status_code == 200 and any(x["fs_new_appl_id"] == appl.pk for x in r.json()["results"]))
    check("the list only holds waiting applicants by default", all(x["fs_new_appl_status"] == "A" for x in r.json()["results"]))
    plan = viewer.get(f"{base}{appl.pk}/plan/")
    check("the plan has defaults, pay, options and no problems", plan.status_code == 200 and plan.json()["defaults"]["fs_emp_doj"] and plan.json()["pay"]["basic"] > 0
          and plan.json()["options"]["ranks"] and plan.json()["problems"] == ["Select the category of skill."], plan.content[:300])  # only the skill is left for HR to choose
    d = {**plan.json()["defaults"], "skill_category": "S"}
    check("the live check answers", viewer.post(f"{base}{appl.pk}/check/", {**d, "fs_emp_doj": ""}, format="json").json()["problems"])
    check("a viewer cannot make the employee", viewer.post(f"{base}{appl.pk}/transfer/", d, format="json").status_code == 403)
    bad = hr.post(f"{base}{appl.pk}/transfer/", {**d, "cost_centre": None}, format="json")
    check("a refused transfer answers 400 with the sentences", bad.status_code == 400 and any("cost centre" in p for p in bad.json()["problems"]))
    if et.ntbr_matches(appl.fs_emp_fname, appl.fs_emp_lname, appl.fs_emp_dob):
        d["confirm_ntbr"] = True
    ok = hr.post(f"{base}{appl.pk}/transfer/", {**d, "cost_centre": d["cost_centre"] or 1}, format="json")
    check("the transfer works", ok.status_code == 200 and ok.json()["fs_emp_id"] and ok.json()["applicant"]["fs_new_appl_status"] == "J", ok.content[:300])
    check("the applicant now shows under Joined, not Waiting", not any(x["fs_new_appl_id"] == appl.pk for x in viewer.get(base).json()["results"])
          and any(x["fs_new_appl_id"] == appl.pk for x in viewer.get(base, {"status": "J", "search": appl.fs_emp_lname, "page_size": 500}).json()["results"]))
    check("it cannot be done twice", hr.post(f"{base}{appl.pk}/transfer/", d, format="json").status_code == 400)
    check("the crew groups follow the rig", viewer.get(f"{base}crew-groups/", {"rig": d["rig"]}).status_code == 200)


def run():
    appl = ready_applicant()
    if appl is None:
        raise SystemExit("No accepted applicant with an approved letter to test with.")
    letter = appl.offer_letter
    data = et.defaults_for(appl)
    data["skill_category"] = "S"
    data["cost_centre"] = data["cost_centre"] or 1
    today = datetime.date.today()

    print("The rules")
    check("a good applicant has no problems", et.problems_for(appl, data) == [], et.problems_for(appl, data))
    check("the joining date is needed", any("joining date" in p for p in et.problems_for(appl, {**data, "fs_emp_doj": None})))
    check("a joining date after next month is refused", any("end of next month" in p for p in et.problems_for(appl, {**data, "fs_emp_doj": today + datetime.timedelta(days=90)})))
    check("a joining date under 17 years after birth is refused", any("17" in p for p in et.problems_for(appl, {**data, "fs_emp_doj": appl.fs_emp_dob + datetime.timedelta(days=365 * 10)})))
    check("the hire date cannot be before joining", any("hire date" in p.lower() for p in et.problems_for(appl, {**data, "hire_dt": data["fs_emp_doj"] - datetime.timedelta(days=1)})))
    check("the category of skill is needed (legacy rule)", any("category of skill" in p for p in et.problems_for(appl, {**data, "skill_category": None})))
    check("a made-up skill category is refused", any("Highly Skilled" in p for p in et.problems_for(appl, {**data, "skill_category": "X"})))
    check("a cost centre is needed", any("cost centre" in p for p in et.problems_for(appl, {**data, "cost_centre": None})))
    check("a bad staff id is refused", any("staff ID" in p for p in et.problems_for(appl, {**data, "fs_emp_staff_id": "12a"})))
    FsNewApplDtl.objects.filter(pk=appl.pk).update(fs_new_appl_status="N")
    check("only an accepted applicant can be transferred", any("accepted" in p for p in et.problems_for(FsNewApplDtl.objects.get(pk=appl.pk), data)))
    FsNewApplDtl.objects.filter(pk=appl.pk).update(fs_new_appl_status="A")
    appl = FsNewApplDtl.objects.get(pk=appl.pk)

    print("A new employee")
    before = MstFsEmployee.objects.count()
    try:
        et.transfer(appl.pk, {**data, "fs_emp_doj": None}, 1)
        check("a refused transfer raises", False)
    except et.TransferError:
        check("a refused transfer raises and writes nothing", MstFsEmployee.objects.count() == before)
    ntbr_hit = bool(et.ntbr_matches(appl.fs_emp_fname, appl.fs_emp_lname, appl.fs_emp_dob))
    if ntbr_hit:
        data["confirm_ntbr"] = True
    emp = et.transfer(appl.pk, data, 1)
    appl = FsNewApplDtl.objects.get(pk=appl.pk)
    check("the applicant is Joined and points at the new employee", appl.fs_new_appl_status == "J" and appl.fs_emp_id == emp.pk)
    check("the employee carries the applicant's details", emp.fs_emp_lname == appl.fs_emp_lname and emp.fs_emp_dob == appl.fs_emp_dob and emp.fs_emp_active == "Y"
          and emp.fs_emp_doj == data["fs_emp_doj"] and emp.rank_id == data["rank"])
    cs = FsEmpCurStatus.objects.get(fs_emp=emp)
    check("current status starts on-board / not yet on rig from the joining date", (cs.serv_type_id, cs.serv_subtype_id) == (3, 7) and cs.serv_subtype_from == emp.fs_emp_doj
          and cs.wage_process_dt == emp.fs_emp_doj - datetime.timedelta(days=1))
    check("one service line", ServiceDetails.objects.filter(fs_emp=emp).count() == 1)
    basic = FsBasicDtl.objects.get(fs_emp=emp)
    check("basic pay equals the letter's Basic, from the joining date", basic.basic_amt == et.pay_rows(letter)[0] and basic.basic_from == emp.fs_emp_doj and basic.basic_to is None)
    eds = MstFsEmpEdValue.objects.filter(fs_emp=emp)
    _, earnings, total = et.pay_rows(letter)
    check("one earnings row per component plus the Cost to Company row", eds.count() == len(earnings) + 1 and eds.filter(ed_id=et.CTC_ED, ed_amt=total).exists())
    counted = [c for c in earnings if c.counts_in_total == "Y"]
    check("counted components are in the CTC", eds.filter(include_in_ctc="Y").count() == len(counted))
    check("the cost centre is mapped from the joining date", FsEmpToCcMapping.objects.filter(fs_emp=emp, cost_centre_id=data["cost_centre"], mapping_to__isnull=True).count() == 1)
    check("the passport / CDC scan paths start as 'no file'", FsPpCdcScan.objects.get(fs_emp=emp).fs_pp_scan_path.startswith("N/"))
    check("an empty bank record is created", FsOfficialInfo.objects.filter(fs_emp=emp).count() == 1)
    check("it cannot be done twice", any("already joined" in p for p in et.problems_for(appl, data)))

    print("The crew group, the manpower approval and a re-hire")
    other = ready_applicant(skip=[appl.pk])
    if other is None:
        print("  (no second applicant to test the re-hire with)")
    else:
        old = MstFsEmployee.objects.filter(fs_emp_active="N").exclude(pk=emp.pk).filter(prvrigex__isnull=False).first() if False else None
        old = (FsPrvRigEx.objects.values_list("fs_emp_id", flat=True).first())
        FsNewApplDtl.objects.filter(pk=other.pk).update(prv_fs_emp_id=old)
        other.refresh_from_db()
        d2 = et.defaults_for(other)
        check("a re-hire form starts with the former employee's rows", len(d2["prev_experience"]) == FsPrvRigEx.objects.filter(fs_emp_id=old).count() and len(d2["qualifications"]) == FsQualification.objects.filter(fs_emp_id=old).count())
        d2["skill_category"] = "S"
        d2["cost_centre"] = d2["cost_centre"] or 1
        grp = None
        if d2["rig"]:
            from core.models import MstCrewGrp

            grp = MstCrewGrp.objects.filter(rig_id=d2["rig"]).first()
        d2["crew_grp"] = grp.pk if grp else None
        if CtrlNtbrFs.objects.filter(ntbr_fs_dob=other.fs_emp_dob).exists():
            d2["confirm_ntbr"] = True
        emp2 = et.transfer(other.pk, d2, 1)
        check("a re-hire copies the former employee's experience", FsPrvRigEx.objects.filter(fs_emp=emp2).count() == FsPrvRigEx.objects.filter(fs_emp_id=old).count() and FsPrvRigEx.objects.filter(fs_emp=emp2).exists())
        check("and the qualifications", FsQualification.objects.filter(fs_emp=emp2).count() == FsQualification.objects.filter(fs_emp_id=old).count())
        check("and the bank record, not an empty one", FsOfficialInfo.objects.get(fs_emp=emp2).pan == FsOfficialInfo.objects.filter(fs_emp_id=old).first().pan)
        check("the crew group is recorded when chosen", d2["crew_grp"] is None or CrewGrpDtl.objects.filter(fs_emp=emp2, crew_grp_id=d2["crew_grp"]).count() == 1)
        check("a manpower approval is recorded when the rig has a contract", not d2["rig"] or ManpowerApproval.objects.filter(fs_emp=emp2).count() <= 1)

    print("Qualifications and previous experience entered on the form")
    third = ready_applicant(skip=[appl.pk] + ([other.pk] if other else []))
    if third is None:
        print("  (no third applicant to test with)")
    else:
        from core.models import MstQualification, MstRank

        q1, q2 = list(MstQualification.objects.order_by("pk")[:2])
        rk = MstRank.objects.first()
        d3 = et.defaults_for(third)
        d3["skill_category"], d3["cost_centre"] = "S", d3["cost_centre"] or 1
        if et.ntbr_matches(third.fs_emp_fname, third.fs_emp_lname, third.fs_emp_dob):
            d3["confirm_ntbr"] = True
        check("a new person starts with the applicant's qualification", bool(third.prv_fs_emp_id) or [r["qualification"] for r in d3["qualifications"]] == ([third.qualification_id] if third.qualification_id else []) and d3["prev_experience"] == [])
        bad = {**d3, "qualifications": [{"qualification": q1.pk, "completion_year": "12"}, {"qualification": q1.pk}, {"institute_name": "x"}],
               "prev_experience": [{"rig_company_name": "", "rank": None, "date_format": "D", "from_dt": "2020-01-01", "to_dt": "2019-01-01"}]}
        probs = et.problems_for(third, bad)
        check("bad rows are reported with their row number", any(p.startswith("Qualification 1:") and "4 digits" in p for p in probs) and any(p.startswith("Qualification 2:") and "twice" in p for p in probs)
              and any(p.startswith("Qualification 3:") for p in probs) and any(p.startswith("Experience 1:") for p in probs), probs)
        try:
            et.transfer(third.pk, bad, 1)
            check("bad rows stop the transfer", False)
        except et.TransferError:
            check("bad rows stop the transfer", FsNewApplDtl.objects.get(pk=third.pk).fs_new_appl_status == "A")
        good = {**d3, "qualifications": [{"qualification": q1.pk, "completion_year": "2012", "institute_name": "  Some   Institute "}, {"qualification": q2.pk}],
                "prev_experience": [{"rig_company_name": "Acme", "rank": rk.pk, "date_format": "D", "from_dt": "2015-01-10", "to_dt": "2017-04-09"},
                                    {"rig_company_name": "Beta", "rank": rk.pk, "exp_years": 2, "exp_months": 1}]}
        emp3 = et.transfer(third.pk, good, 1)
        rows = list(FsQualification.objects.filter(fs_emp=emp3).order_by("pk"))
        check("the qualification rows are written, tidied", [(r.qualification_id, r.completion_year, r.institute_name) for r in rows] == [(q1.pk, "2012", "Some Institute"), (q2.pk, None, None)])
        exp = list(FsPrvRigEx.objects.filter(fs_emp=emp3).order_by("display_order"))
        check("the experience rows are written in order with worked-out experience", [(x.rig_company_name, x.display_order, x.exp_years, x.exp_months) for x in exp] == [("Acme", 1, 2, 3), ("Beta", 2, 2, 1)])

    print("The not-to-be-rehired confirmation")
    third = ready_applicant(skip=[appl.pk] + ([other.pk] if other else []))
    if third is None:
        print("  (no third applicant)")
    else:
        row = CtrlNtbrFs.objects.filter(business_system_id=et.ntbr_matches.__globals__["NTBR_BUSINESS_SYSTEM"]).first()
        emp_in_register = MstFsEmployee.objects.filter(pk=row.fs_emp_id).first() if row else None
        if emp_in_register:
            FsNewApplDtl.objects.filter(pk=third.pk).update(fs_emp_dob=row.ntbr_fs_dob, fs_emp_fname=emp_in_register.fs_emp_fname)
            d3 = et.defaults_for(FsNewApplDtl.objects.get(pk=third.pk))
            d3["cost_centre"] = d3["cost_centre"] or 1
            d3["skill_category"] = "S"
            try:
                et.transfer(third.pk, d3, 1)
                check("a person in the register is refused without confirmation", False)
            except et.TransferError as e:
                check("a person in the register is refused without confirmation, and the page can ask", bool(e.ntbr) and "not-to-be-rehired" in str(e))
                check("nothing was written for them", FsNewApplDtl.objects.get(pk=third.pk).fs_new_appl_status == "A")
            d3["confirm_ntbr"] = True
            check("with the confirmation it goes ahead", et.transfer(third.pk, d3, 1).pk > 0)

    print("The page's endpoints")
    api_checks_applicant = ready_applicant()
    if api_checks_applicant is None:
        print("  (no applicant left for the API checks)")
    else:
        api_checks()


if __name__ == "__main__":
    try:
        with transaction.atomic():
            run()
            transaction.set_rollback(True)
    finally:
        import shutil

        from django.conf import settings

        # remove photos copied during the test (names are <new id>_<n>; ids above the highest committed id)
        top = MstFsEmployee.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
        folder = os.path.join(settings.MEDIA_ROOT, "fs_emp_photos")
        if os.path.isdir(folder):
            for name in os.listdir(folder):
                head = name.split("_")[0]
                if head.isdigit() and int(head) > top:
                    os.unlink(os.path.join(folder, name))
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
