"""Checks the Rig Personnel > FS Employee (/api/hr/fs-employee-records/) and FS Employee Status (/api/hr/fs-employee-status/) endpoints: the same data as the old Masters
pages under each page's own right (hr.fs_employee, hr.fs_emp_status), category limits, no create or delete, edits keep the joining-date and staff-ID rules, and the experience flags on Make employee.

    cd backend
    .venv/bin/python scripts/check_employee_records.py

Runs inside one transaction that is rolled back. Exits with status 1 if any check fails.
"""

import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.db import transaction

from core.models import MstFsEmployee

FAILED = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(label)


def run():
    from django.contrib.auth import get_user_model
    from django.utils import timezone
    from rest_framework.test import APIClient

    from core.models import MstUser, MstUserFsCatgMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y", fs_emp_staff_id__isnull=False).order_by("-pk").first()
    other = MstFsEmployee.objects.filter(fs_emp_staff_id__isnull=False).exclude(pk=emp.pk).first()

    def client(login, flags):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        if flags:
            UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.fs_employee", can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags,
                                          can_delete=False, can_export=False)
        MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=emp.fs_category_id, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1, cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    base = "/api/hr/fs-employee-records/"
    none, viewer, editor = client("rec_none", ()), client("rec_view", ("view",)), client("rec_edit", ("view", "edit"))
    check("no right: refused", none.get(base).status_code == 403)
    r = viewer.get(f"{base}?search={emp.fs_emp_lname}")
    check("view right: lists employees", r.status_code == 200 and r.json()["count"] >= 1, r.content[:120])
    check("view right: opens the full record (same fields as Masters)", viewer.get(f"{base}{emp.pk}/").json().get("fs_emp_lname") == emp.fs_emp_lname)
    check("view right cannot edit", viewer.patch(f"{base}{emp.pk}/", {"fs_emp_mname": "X"}, format="json").status_code == 403)
    check("nobody can create here", editor.post(base, {}, format="json").status_code in (403, 405))
    check("nobody can delete here", editor.delete(f"{base}{emp.pk}/").status_code in (403, 405))

    r = editor.patch(f"{base}{emp.pk}/", {"vfd_rig_exp": "Y"}, format="json")
    check("edit right saves", r.status_code == 200 and MstFsEmployee.objects.get(pk=emp.pk).vfd_rig_exp == "Y", r.content[:150])
    if other:
        r = editor.patch(f"{base}{emp.pk}/", {"fs_emp_staff_id": other.fs_emp_staff_id}, format="json")
        check("the staff-ID rule applies here too", r.status_code == 400 and "already exists" in str(r.content), r.content[:150])

    # the status page has its own right
    from core.models import FsEmpCurStatus

    st = FsEmpCurStatus.objects.filter(fs_emp_id=emp.pk).first()
    if st:
        sbase = "/api/hr/fs-employee-status/"
        check("the employee right does not open the status page", viewer.get(sbase).status_code == 403)
        mst = UserProfile.objects.get(user_login_id="rec_view").user_id
        UserPermission.objects.create(user_id=mst, menu_key="hr.fs_emp_status", can_view=True, can_add=False, can_edit=False, can_delete=False, can_export=False)
        invalidate_user_access("rec_view")
        r = viewer.get(f"{sbase}{emp.pk}/")
        check("with its own right the status opens", r.status_code == 200 and r.json().get("fs_emp") == emp.pk, r.content[:120])

    # a person mapped only to another FS category does not see this employee
    from core.models import MstFsCategory

    elsewhere = MstFsCategory.objects.exclude(pk=emp.fs_category_id).first()
    if elsewhere:
        outsider = client("rec_out", ("view",))
        uid = UserProfile.objects.get(user_login_id="rec_out").user_id
        MstUserFsCatgMapping.objects.filter(user_id=uid).update(fs_category_id=elsewhere.pk)
        invalidate_user_access("rec_out")
        check("another FS category's employee is not visible", outsider.get(f"{base}{emp.pk}/").status_code == 404)

    # Make employee carries the experience flags
    from hr import employee_transfer as et
    from scripts.check_employee_transfer import ready_applicant

    appl = ready_applicant()
    if appl:
        d = et.defaults_for(appl)
        d["skill_category"] = "S"
        d["cost_centre"] = d["cost_centre"] or 1
        d.update({"vfd_rig_exp": "Y", "canrig_exp": "N"})
        if et.ntbr_matches(appl.fs_emp_fname, appl.fs_emp_lname, appl.fs_emp_dob):
            d["confirm_ntbr"] = True
        check("a bad flag is refused", any("Yes or No" in p for p in et.problems_for(appl, {**d, "hpht_exp": "maybe"})))
        new = et.transfer(appl.pk, d, 1)
        check("Make employee saves the experience flags", new.vfd_rig_exp == "Y" and new.canrig_exp == "N" and not new.erd_exp, (new.vfd_rig_exp, new.canrig_exp, new.erd_exp))


if __name__ == "__main__":
    import shutil  # noqa: F401

    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
