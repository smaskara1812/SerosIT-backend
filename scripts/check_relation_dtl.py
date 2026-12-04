"""Checks Rig Personnel > FS Relation Details (/api/hr/fs-relations/): rights, FS-category limit, the date / passport / gender / ECNR rules, employee locked on edit,
filter by employee, export, delete, and that the relation list comes from the Masters relation table.

    cd backend
    .venv/bin/python scripts/check_relation_dtl.py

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

    from core.models import MstCountry, MstFsCategory, MstFsEmployee, MstLocation, MstRelationDtl, MstUser, MstUserFsCatgMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access
    from hr.models import FsRelationDtl

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y").order_by("-pk").first()
    rel = MstRelationDtl.objects.first()
    country, place = MstCountry.objects.first(), MstLocation.objects.first()
    today = datetime.date.today()

    def client(login, flags, category=None):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        if flags:
            UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.fs_relation_dtl", can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags,
                                          can_delete="delete" in flags, can_export="export" in flags)
        MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=category or emp.fs_category_id, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                            cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    base = "/api/hr/fs-relations/"
    none = client("rel_none", ())
    viewer = client("rel_view", ("view",))
    full = client("rel_full", ("view", "add", "edit", "delete", "export"))
    body = {"fs_emp": emp.pk, "fs_relation_name": "  Test   Person ", "relation": rel.pk, "gender": "F", "fs_rel_pp_ecnr": "Y"}

    check("no right: refused", none.get(base).status_code == 403)
    check("view right lists", viewer.get(base).status_code == 200)
    check("view right cannot add", viewer.post(base, body, format="json").status_code == 403)

    r = full.post(base, body, format="json")
    check("a person can be added", r.status_code == 201, r.content[:200])
    new = r.json() if r.status_code == 201 else {}
    pk = new.get("fs_relation_id")
    check("name spaces tidied, employee details come with the row", new.get("fs_relation_name") == "Test Person" and new.get("fs_emp_staff_id") == emp.fs_emp_staff_id
          and new.get("relation_name") == rel.relation, str(new)[:200])

    def bad(label, extra, field, text=None):
        r = full.post(base, {**body, **extra}, format="json")
        check(label, r.status_code == 400 and field in r.json() and (text is None or text in str(r.json()[field])), r.content[:200])

    bad("gender must be M or F", {"gender": "X"}, "gender")
    bad("gender is required", {"gender": None}, "gender")
    bad("ECNR must be Y or N", {"fs_rel_pp_ecnr": "Q"}, "fs_rel_pp_ecnr")
    bad("birth date must be before today", {"fs_rel_dob": today.isoformat()}, "fs_rel_dob")
    bad("a half-filled passport needs the rest", {"fs_rel_pp_no": "A123"}, "fs_rel_pp_dt")
    full_pp = {"fs_rel_pp_no": "ab1234", "fs_rel_pp_dt": "2015-01-01", "fs_rel_pp_country": country.pk, "fs_rel_pp_place": place.pk, "fs_rel_pp_valid_till": "2025-01-01"}
    bad("passport number: letters and digits only", {**full_pp, "fs_rel_pp_no": "AB-12"}, "fs_rel_pp_no")
    bad("passport date must be before today", {**full_pp, "fs_rel_pp_dt": (today + datetime.timedelta(days=1)).isoformat()}, "fs_rel_pp_dt")
    bad("passport date must be after the birth date", {**full_pp, "fs_rel_dob": "2016-01-01"}, "fs_rel_pp_dt", "date of birth")
    bad("valid-until must be after the passport date", {**full_pp, "fs_rel_pp_valid_till": "2015-01-01"}, "fs_rel_pp_valid_till")
    r = full.post(base, {**body, **full_pp, "fs_rel_dob": "1990-01-01"}, format="json")
    check("a complete passport is accepted (number upper-cased)", r.status_code == 201 and r.json()["fs_rel_pp_no"] == "AB1234", r.content[:200])

    check("the employee cannot be changed", full.patch(f"{base}{pk}/", {"fs_emp": MstFsEmployee.objects.exclude(pk=emp.pk).first().pk}, format="json").status_code == 400)
    r = full.patch(f"{base}{pk}/", {"fs_rel_pob": "Pune"}, format="json")
    check("a row can be edited", r.status_code == 200 and FsRelationDtl.objects.get(pk=pk).fs_rel_pob == "Pune", r.content[:150])
    r = full.get(f"{base}?fs_emp={emp.pk}")
    check("list filters by employee", r.status_code == 200 and r.json()["count"] >= 2 and all(x["fs_emp"] == emp.pk for x in r.json()["results"]))
    check("export works", full.get(f"{base}export/").status_code == 200)
    check("viewer without export is refused", viewer.get(f"{base}export/").status_code == 403)

    elsewhere = MstFsCategory.objects.exclude(pk=emp.fs_category_id).first()
    if elsewhere:
        outsider = client("rel_out", ("view", "add"), category=elsewhere.pk)
        check("another FS category's rows are not visible", outsider.get(f"{base}{pk}/").status_code == 404)
        check("cannot add for another category's employee", outsider.post(base, body, format="json").status_code == 400)

    check("delete refused without the right", viewer.delete(f"{base}{pk}/").status_code == 403)
    check("delete works with the right", full.delete(f"{base}{pk}/").status_code == 204 and not FsRelationDtl.objects.filter(pk=pk).exists())

    admin = get_user_model().objects.get(username="admin")
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(admin)
    r = c.post(base, body, format="json")
    check("the built-in admin can add (user id falls back)", r.status_code == 201, r.content[:150])


with transaction.atomic():
    run()
    transaction.set_rollback(True)

print("\nAll checks passed." if not FAILED else f"\n{len(FAILED)} check(s) FAILED: " + "; ".join(FAILED))
sys.exit(1 if FAILED else 0)
