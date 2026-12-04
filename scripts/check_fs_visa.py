"""Checks Rig Personnel > FS Visa Details (/api/hr/fs-visas/): rights, FS-category limit, visa number rule, visa date not in the future, valid-till after visa date,
no duplicate employee + country + number, employee locked on edit, validity state and filter, search and export.

    cd backend
    .venv/bin/python scripts/check_fs_visa.py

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

    from core.models import MstCountry, MstFsCategory, MstFsEmployee, MstLocation, MstUser, MstUserFsCatgMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access
    from hr.models import FsVisa

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y").order_by("-pk").first()
    emp2 = MstFsEmployee.objects.filter(fs_emp_active="Y", fs_category_id=emp.fs_category_id).exclude(pk=emp.pk).order_by("-pk").first()
    c1, c2 = list(MstCountry.objects.order_by("pk")[:2])
    loc = MstLocation.objects.first()
    FsVisa.objects.filter(fs_emp=emp).delete()
    today = datetime.date.today()
    d = lambda n: (today + datetime.timedelta(days=n)).isoformat()

    def client(login, flags, category=None):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        if flags:
            UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.fs_visa", can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags,
                                          can_delete="delete" in flags, can_export="export" in flags)
        MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=category or emp.fs_category_id, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                            cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    base = "/api/hr/fs-visas/"
    none, viewer = client("vis_none", ()), client("vis_view", ("view",))
    full = client("vis_full", ("view", "add", "edit", "delete", "export"))
    body = {"fs_emp": emp.pk, "country": c1.pk, "fs_visa_no": "ab12345", "fs_visa_dt": d(-100), "fs_visa_valid_till": d(200), "location": loc.pk}

    check("no right: refused", none.get(base).status_code == 403)
    check("view right lists", viewer.get(base).status_code == 200)
    check("view right cannot add", viewer.post(base, body, format="json").status_code == 403)

    r = full.post(base, body, format="json")
    a = r.json() if r.status_code == 201 else {}
    check("a visa can be added", r.status_code == 201, r.content[:250])
    check("number upper-cased", a.get("fs_visa_no") == "AB12345", a)
    check("employee details and validity come with the row", a.get("fs_emp_staff_id") == emp.fs_emp_staff_id and a.get("validity") == "valid" and a.get("country_name") == c1.country_name)
    pk = a.get("fs_visa_id")
    check("audit columns filled", FsVisa.objects.get(pk=pk).cr_user_id is not None)

    check("same employee + country + number refused", full.post(base, body, format="json").status_code == 400)
    check("same number for another country is fine", full.post(base, {**body, "country": c2.pk}, format="json").status_code == 201)
    check("number with a symbol refused", full.post(base, {**body, "fs_visa_no": "AB-12"}, format="json").status_code == 400)
    check("blank number refused", full.post(base, {**body, "fs_visa_no": "  "}, format="json").status_code == 400)
    check("number over 15 refused", full.post(base, {**body, "fs_visa_no": "A" * 16}, format="json").status_code == 400)
    check("visa date in the future refused", full.post(base, {**body, "fs_visa_no": "F1", "fs_visa_dt": d(1), "fs_visa_valid_till": d(400)}, format="json").status_code == 400)
    check("visa date today is allowed", full.post(base, {**body, "fs_visa_no": "T1", "fs_visa_dt": d(0), "fs_visa_valid_till": d(400)}, format="json").status_code == 201)
    check("valid-till equal to visa date refused", full.post(base, {**body, "fs_visa_no": "E1", "fs_visa_valid_till": body["fs_visa_dt"]}, format="json").status_code == 400)
    check("valid-till before visa date refused", full.post(base, {**body, "fs_visa_no": "E2", "fs_visa_valid_till": d(-200)}, format="json").status_code == 400)
    for k in ("country", "fs_visa_dt", "fs_visa_valid_till", "fs_visa_no"):
        check(f"{k} is required", full.post(base, {x: v for x, v in {**body, "fs_visa_no": "R1"}.items() if x != k}, format="json").status_code == 400)
    nl = {x: v for x, v in body.items() if x != "location"}
    r = full.post(base, {**nl, "fs_visa_no": "L1"}, format="json")
    check("location is optional", r.status_code == 201 and r.json()["location_name"] == "")
    r = full.post(base, {**nl, "fs_visa_no": "L2", "location_other": "  Some   Port "}, format="json")
    check("a typed location is kept and tidied", r.status_code == 201 and r.json()["location_name"] == "Some Port")
    check("list location and typed location together refused", full.post(base, {**body, "fs_visa_no": "L3", "location_other": "x"}, format="json").status_code == 400)
    check("typed location over 50 refused", full.post(base, {**nl, "fs_visa_no": "L4", "location_other": "x" * 51}, format="json").status_code == 400)
    r = full.post(base, {**body, "fs_visa_no": "OLD1", "fs_visa_dt": d(-900), "fs_visa_valid_till": d(-30)}, format="json")
    check("an already expired visa can be kept as history", r.status_code == 201 and r.json()["validity"] == "expired")
    r = full.post(base, {**body, "fs_visa_no": "SOON1", "fs_visa_valid_till": d(30)}, format="json")
    check("expiring soon flagged", r.status_code == 201 and r.json()["validity"] == "soon")

    # editing: everything but the employee
    r = full.patch(f"{base}{pk}/", {"fs_visa_no": "zz99", "country": c2.pk, "fs_visa_valid_till": d(500)}, format="json")
    check("number, country and dates can change", r.status_code == 200 and FsVisa.objects.get(pk=pk).fs_visa_no == "ZZ99", r.content[:200])
    check("edit into a duplicate refused", full.patch(f"{base}{pk}/", {"fs_visa_no": "AB12345"}, format="json").status_code == 400)
    check("editing a row alone is not a duplicate of itself", full.patch(f"{base}{pk}/", {"location": loc.pk}, format="json").status_code == 200)
    check("valid-till before visa date refused on edit", full.patch(f"{base}{pk}/", {"fs_visa_valid_till": d(-500)}, format="json").status_code == 400)
    if emp2:
        check("employee can't be changed", full.patch(f"{base}{pk}/", {"fs_emp": emp2.pk}, format="json").status_code == 400)
    check("view right cannot edit", viewer.patch(f"{base}{pk}/", {"location": loc.pk}, format="json").status_code == 403)

    other_cat = MstFsCategory.objects.exclude(pk=emp.fs_category_id).first()
    if other_cat:
        outsider = client("vis_out", ("view", "add"), category=other_cat.pk)
        check("another FS category's employee not visible", outsider.get(f"{base}{pk}/").status_code == 404)
        check("cannot add for another category's employee", outsider.post(base, {**body, "fs_visa_no": "X9"}, format="json").status_code == 400)

    ids = lambda q: {x["fs_visa_no"] for x in full.get(f"{base}?fs_emp={emp.pk}&{q}").json()["results"]}
    check("filter expired", ids("validity=expired") == {"OLD1"}, ids("validity=expired"))
    check("filter expiring soon", ids("validity=soon") == {"SOON1"}, ids("validity=soon"))
    check("filter still valid keeps soon, drops expired", "SOON1" in ids("validity=valid") and "OLD1" not in ids("validity=valid"))
    check("filter by employee", {x["fs_emp"] for x in full.get(f"{base}?fs_emp={emp.pk}").json()["results"]} == {emp.pk})
    check("filter by country", all(x["country"] == c2.pk for x in full.get(f"{base}?country={c2.pk}").json()["results"]))
    check("search by visa number", full.get(f"{base}?search=SOON1").json()["count"] >= 1)
    check("export works with the export right", full.get(f"{base}export/?fs_emp={emp.pk}").status_code == 200)
    check("export refused without the right", viewer.get(f"{base}export/").status_code == 403)
    check("delete works", full.delete(f"{base}{pk}/").status_code in (200, 204) and not FsVisa.objects.filter(pk=pk).exists())
    check("delete refused without the right", viewer.delete(f"{base}{FsVisa.objects.filter(fs_emp=emp).first().pk}/").status_code == 403)


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
