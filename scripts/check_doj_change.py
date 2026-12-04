"""Checks that changing an employee's joining date moves everything dated from the old one (hr/employee_dates.py, legacy Trg_MFSEMP_UPD_DOJ).

    cd backend
    .venv/bin/python scripts/check_doj_change.py

Builds a throw-away employee through the transfer service inside one transaction that is rolled back. Exits with status 1 if any check fails.
"""

import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

import django.utils.timezone

from django.db import transaction

from core.models import FsEmpCurStatus, MstFsEmployee
from hr import employee_dates as ed
from hr import employee_transfer as et
from hr.models import CrewGrpDtl, FsBasicDtl, FsEmpToCcMapping, FsNewApplDtl, MstFsEmpEdValue, ServiceDetails
from scripts.check_employee_transfer import ready_applicant

FAILED = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(label)


def run():
    appl = ready_applicant()
    if appl is None:
        raise SystemExit("No accepted applicant with an approved letter to test with.")
    data = et.defaults_for(appl)
    data["skill_category"] = "S"
    data["cost_centre"] = data["cost_centre"] or 1
    if et.ntbr_matches(appl.fs_emp_fname, appl.fs_emp_lname, appl.fs_emp_dob):
        data["confirm_ntbr"] = True
    emp = et.transfer(appl.pk, data, 1)
    old = emp.fs_emp_doj
    new = old - datetime.timedelta(days=5)

    print("Moving the joining date")
    check("nothing happens when the date is the same or empty", ed.on_doj_changed(emp, old, old) == {} and ed.on_doj_changed(emp, old, None) == {})
    moved = ed.on_doj_changed(emp, old, new, 1)
    check("service line moved", ServiceDetails.objects.filter(fs_emp=emp, serv_subtype_from=new).count() == 1 and not ServiceDetails.objects.filter(fs_emp=emp, serv_subtype_from=old).exists())
    cs = FsEmpCurStatus.objects.get(fs_emp=emp)
    check("current status moved", cs.serv_subtype_from == new and cs.cur_rank_from == new and cs.wage_process_dt == new - datetime.timedelta(days=1))
    basic = FsBasicDtl.objects.filter(fs_emp=emp)
    check("basic pay moved, upgrade date not before it", basic.exists() and all(b.basic_from == new and b.upgrade_dt >= new for b in basic))
    check("earnings moved", MstFsEmpEdValue.objects.filter(fs_emp=emp, fs_emp_ed_value_from=old).count() == 0)
    check("cost centre moved", FsEmpToCcMapping.objects.filter(fs_emp=emp, mapping_from=old).count() == 0)
    check("crew group not left on the old date", CrewGrpDtl.objects.filter(fs_emp=emp, crew_grp_from=old).count() == 0)
    check("offer letter date moved", FsNewApplDtl.objects.get(pk=appl.pk).offer_letter.fs_offer_letter_doj == new)
    check("a summary of what moved comes back", moved.get("service_details") == 1 and moved.get("cur_status") == 1, moved)
    check("a later upgrade date is kept", all(b.upgrade_dt >= new for b in basic))

    print("Crew change date (legacy Prc_Crew_Schedule_Rotation)")
    from core.models import MstCrewGrp
    from hr.models import CrewGrpRotation

    check("no crew group means no approximate end", ed.next_crew_change(emp.pk, 3) is None)
    grp = MstCrewGrp.objects.first()
    if grp:
        day = datetime.timedelta(days=1)
        CrewGrpDtl.objects.create(fs_emp=emp, rig_id=ServiceDetails.objects.get(fs_emp=emp).rig_id or grp.rig_id, crew_grp=grp, crew_grp_from=new, cr_user_id=1, cr_dt=django.utils.timezone.now())
        CrewGrpRotation.objects.filter(crew_grp=grp).delete()  # rolled back at the end; makes the dates below the only ones
        for on, off in ((new - 10 * day, new - 3 * day), (new + 14 * day, new + 28 * day), (new + 42 * day, new + 56 * day)):
            CrewGrpRotation.objects.create(crew_grp=grp, relieving_crew_grp=grp, crew_grp_on_dt=on, crew_grp_off_dt=off, cr_user_id=1, cr_dt=django.utils.timezone.now())
        check("onboard line ends on the first OFF date after it starts", ed.next_crew_change(emp.pk, 3) == new + 28 * day)
        check("offboard line ends on the first ON date after it starts", ed.next_crew_change(emp.pk, 4) == new + 14 * day)
        check("other service types have no date", ed.next_crew_change(emp.pk, 5) is None)
        CrewGrpDtl.objects.filter(fs_emp=emp).update(crew_grp_to=new + 5 * day)
        check("a closed crew group is ignored", ed.next_crew_change(emp.pk, 3) is None)
        CrewGrpDtl.objects.filter(fs_emp=emp).update(crew_grp_to=None)
        before = new
        new2 = new + 2 * day
        ed.on_doj_changed(emp, new, new2, 1)
        check("moving the date recomputes the end from the rotation", ServiceDetails.objects.get(fs_emp=emp).appx_end_dt == new + 28 * day,
              ServiceDetails.objects.get(fs_emp=emp).appx_end_dt)
        check("status and service line agree", FsEmpCurStatus.objects.get(fs_emp=emp).appx_end_dt == ServiceDetails.objects.get(fs_emp=emp).appx_end_dt)
        ed.on_doj_changed(emp, new2, new, 1)
    else:
        print("  (no crew groups to test with)")

    print("Through the Masters API")
    MstFsEmployee.objects.filter(pk=emp.pk).update(fs_emp_doj=new)  # the function above moves the records; the edit itself is the API's job
    from django.contrib.auth import get_user_model
    from rest_framework.test import APIClient

    user = get_user_model().objects.create_user(username="doj_admin", password="x", is_superuser=True, is_staff=True)
    from core.models import UserProfile

    UserProfile.objects.create(user_id=999999, user_login_id="doj_admin", is_app_admin=True)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(user)
    third = new + datetime.timedelta(days=2)
    r = c.patch(f"/api/masters/fs-employees/{emp.pk}/", {"fs_emp_doj": third.isoformat()}, format="json")
    check("the edit is accepted", r.status_code == 200, r.content[:200])
    check("the records follow the edit", ServiceDetails.objects.filter(fs_emp=emp, serv_subtype_from=third).exists()
          and FsEmpCurStatus.objects.get(fs_emp=emp).cur_rank_from == third)
    r = c.patch(f"/api/masters/fs-employees/{emp.pk}/", {"fs_emp_fname": emp.fs_emp_fname}, format="json")
    check("an edit that leaves the date alone moves nothing", r.status_code == 200 and ServiceDetails.objects.filter(fs_emp=emp, serv_subtype_from=third).exists())

    print("Staff ID rule")
    other = MstFsEmployee.objects.exclude(pk=emp.pk).filter(fs_emp_staff_id__isnull=False).first()
    if other:
        r = c.patch(f"/api/masters/fs-employees/{emp.pk}/", {"fs_emp_staff_id": other.fs_emp_staff_id}, format="json")
        check("a staff ID already used is refused", r.status_code == 400 and "already exists" in str(r.content), r.content[:200])
        r = c.patch(f"/api/masters/fs-employees/{other.pk}/", {"fs_emp_staff_id": other.fs_emp_staff_id}, format="json")
        check("keeping your own staff ID is fine", r.status_code == 200, r.content[:200])
        nxt = ready_applicant()
        if nxt:
            d2 = et.defaults_for(nxt)
            d2["skill_category"] = "S"
            check("the transfer refuses it too", any("already exists" in p for p in et.problems_for(nxt, {**d2, "fs_emp_staff_id": other.fs_emp_staff_id})))


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
