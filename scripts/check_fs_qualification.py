"""Checks Rig Personnel > FS Employee Qualifications (/api/hr/fs-qualifications/): rights, FS-category limit, one row per employee + qualification, the completion-year rule,
text tidy-up and lengths, employee and qualification locked on edit while the rest can change, filters, search and export.

    cd backend
    .venv/bin/python scripts/check_fs_qualification.py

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

FAILED = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(label)


def run():
    from django.contrib.auth import get_user_model
    from django.utils import timezone
    from rest_framework.test import APIClient

    from core.models import MstFsCategory, MstFsEmployee, MstLocation, MstQualification, MstUser, MstUserFsCatgMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access
    from hr.models import FsQualification

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y").order_by("-pk").first()
    emp2 = MstFsEmployee.objects.filter(fs_emp_active="Y", fs_category_id=emp.fs_category_id).exclude(pk=emp.pk).order_by("-pk").first()
    q1, q2 = list(MstQualification.objects.order_by("pk")[:2])
    loc = MstLocation.objects.first()
    this_year = datetime.date.today().year
    FsQualification.objects.filter(fs_emp=emp).delete()

    def client(login, flags, category=None):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        if flags:
            UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.fs_qualification", can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags,
                                          can_delete="delete" in flags, can_export="export" in flags)
        MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=category or emp.fs_category_id, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                            cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    base = "/api/hr/fs-qualifications/"
    none, viewer = client("qua_none", ()), client("qua_view", ("view",))
    full = client("qua_full", ("view", "add", "edit", "delete", "export"))
    body = {"fs_emp": emp.pk, "qualification": q1.pk}

    check("no right: refused", none.get(base).status_code == 403)
    check("view right lists", viewer.get(base).status_code == 200)
    check("view right cannot add", viewer.post(base, body, format="json").status_code == 403)

    r = full.post(base, {**body, "completion_year": "2012", "institute_name": "  Some   Institute ", "marks_obtained": " 72% ", "remarks": " ok ", "location": loc.pk}, format="json")
    a = r.json() if r.status_code == 201 else {}
    check("a row can be added", r.status_code == 201, r.content[:250])
    check("text tidied", (a.get("institute_name"), a.get("marks_obtained"), a.get("remarks")) == ("Some Institute", "72%", "ok"), a)
    check("employee and qualification details come with the row", a.get("qualification_abrv") == q1.qualification_abrv and a.get("fs_emp_staff_id") == emp.fs_emp_staff_id)
    pk = a.get("fs_qualification_id")

    check("same employee + qualification refused", full.post(base, body, format="json").status_code == 400)
    check("another qualification is fine", full.post(base, {**body, "qualification": q2.pk}, format="json").status_code == 201)
    check("year must be 4 digits", full.post(base, {"fs_emp": emp.pk, "qualification": MstQualification.objects.order_by("pk")[2].pk, "completion_year": "12"}, format="json").status_code == 400)
    third = MstQualification.objects.order_by("pk")[2]
    check("year in the future refused", full.post(base, {"fs_emp": emp.pk, "qualification": third.pk, "completion_year": str(this_year + 1)}, format="json").status_code == 400)
    check("this year is allowed", full.post(base, {"fs_emp": emp.pk, "qualification": third.pk, "completion_year": str(this_year)}, format="json").status_code == 201)
    check("letters in the year refused", full.post(base, {"fs_emp": emp.pk, "qualification": MstQualification.objects.order_by("pk")[3].pk, "completion_year": "20ab"}, format="json").status_code == 400)
    check("institute over 50 refused", full.post(base, {"fs_emp": emp.pk, "qualification": MstQualification.objects.order_by("pk")[3].pk, "institute_name": "x" * 51}, format="json").status_code == 400)
    check("marks over 10 refused", full.post(base, {"fs_emp": emp.pk, "qualification": MstQualification.objects.order_by("pk")[3].pk, "marks_obtained": "x" * 11}, format="json").status_code == 400)

    # editing: everything but employee and qualification can change
    r = full.patch(f"{base}{pk}/", {"completion_year": "2013", "institute_name": "New Institute", "marks_obtained": "80", "remarks": "", "location": None}, format="json")
    row = FsQualification.objects.get(pk=pk)
    check("year, institute, marks, remark and location can change", r.status_code == 200 and (row.completion_year, row.institute_name, row.marks_obtained, row.remarks, row.location_id) == ("2013", "New Institute", "80", None, None), r.content[:200])
    check("blank year is stored as empty", full.patch(f"{base}{pk}/", {"completion_year": ""}, format="json").status_code == 200 and FsQualification.objects.get(pk=pk).completion_year is None)
    check("qualification can't be changed", full.patch(f"{base}{pk}/", {"qualification": q2.pk}, format="json").status_code == 400)
    if emp2:
        check("employee can't be changed", full.patch(f"{base}{pk}/", {"fs_emp": emp2.pk}, format="json").status_code == 400)
    check("view right cannot edit", viewer.patch(f"{base}{pk}/", {"remarks": "x"}, format="json").status_code == 403)

    # an old row with an old-style year still saves when untouched
    legacy = FsQualification.objects.create(fs_emp=emp, qualification=MstQualification.objects.order_by("pk")[4], completion_year=None, cr_user_id=1, cr_dt=timezone.now())
    check("a row without a year can be edited", full.patch(f"{base}{legacy.pk}/", {"remarks": "later"}, format="json").status_code == 200)

    # category limit
    other_cat = MstFsCategory.objects.exclude(pk=emp.fs_category_id).first()
    if other_cat:
        outsider = client("qua_out", ("view", "add"), category=other_cat.pk)
        check("another FS category's employee not visible", outsider.get(f"{base}{pk}/").status_code == 404)
        check("cannot add for another category's employee", outsider.post(base, {"fs_emp": emp.pk, "qualification": MstQualification.objects.order_by("pk")[5].pk}, format="json").status_code == 400)

    # filters, search, export, delete
    check("filter by employee", {x["fs_emp"] for x in full.get(f"{base}?fs_emp={emp.pk}").json()["results"]} == {emp.pk})
    check("filter by qualification", all(x["qualification"] == q2.pk for x in full.get(f"{base}?qualification={q2.pk}").json()["results"]))
    check("search by qualification", full.get(f"{base}?search={q2.qualification_name[:6]}").json()["count"] >= 1)
    check("export works with the export right", full.get(f"{base}export/?fs_emp={emp.pk}").status_code == 200)
    check("export refused without the right", viewer.get(f"{base}export/").status_code == 403)
    check("delete works", full.delete(f"{base}{pk}/").status_code in (200, 204) and not FsQualification.objects.filter(pk=pk).exists())
    check("delete refused without the right", viewer.delete(f"{base}{legacy.pk}/").status_code == 403)


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
