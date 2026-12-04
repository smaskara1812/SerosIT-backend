"""Checks Rig Personnel > FS Previous Rig Experience (/api/hr/fs-prv-rig-exp/): rights, FS-category limit, the period rules per format (Date / Month / Year), experience
worked out from the dates, typed experience limits, rig -> name and subtype, locked employee, display order (add at end, swap, delete renumbers), filters and export.

    cd backend
    .venv/bin/python scripts/check_fs_prv_rig_exp.py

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

    from core.models import MstFsCategory, MstFsEmployee, MstRank, MstRig, MstUser, MstUserFsCatgMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access
    from hr.models import FsPrvRigEx

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y").order_by("-pk").first()
    emp2 = MstFsEmployee.objects.filter(fs_emp_active="Y", fs_category_id=emp.fs_category_id).exclude(pk=emp.pk).order_by("-pk").first()
    rank = MstRank.objects.first()
    rig = MstRig.objects.exclude(rig_subtype__isnull=True).first()
    today = datetime.date.today()

    def client(login, flags, category=None):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        if flags:
            UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.fs_prv_rig_exp", can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags,
                                          can_delete="delete" in flags, can_export="export" in flags)
        MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=category or emp.fs_category_id, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                            cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    base = "/api/hr/fs-prv-rig-exp/"
    none, viewer = client("pre_none", ()), client("pre_view", ("view",))
    full = client("pre_full", ("view", "add", "edit", "delete", "export"))
    FsPrvRigEx.objects.filter(fs_emp=emp).delete()
    body = {"fs_emp": emp.pk, "rig_company_name": "  Acme   Drilling ", "rank": rank.pk, "date_format": "D", "from_dt": "2015-01-10", "to_dt": "2017-04-09"}

    check("no right: refused", none.get(base).status_code == 403)
    check("view right lists", viewer.get(base).status_code == 200)
    check("view right cannot add", viewer.post(base, body, format="json").status_code == 403)

    r = full.post(base, body, format="json")
    a = r.json() if r.status_code == 201 else {}
    check("a row can be added", r.status_code == 201, r.content[:250])
    check("company spaces tidied", a.get("rig_company_name") == "Acme Drilling")
    check("Date: experience = calendar months between (27 months -> 2 y 3 m)", (a.get("exp_years"), a.get("exp_months")) == (2, 3), (a.get("exp_years"), a.get("exp_months")))
    check("new row gets order 1", a.get("display_order") == 1)

    def post(**kw):
        return full.post(base, {**body, **kw}, format="json")

    check("From and To both needed", post(to_dt=None).status_code == 400)
    check("To must be after From (Date)", post(from_dt="2016-01-01", to_dt="2016-01-01").status_code == 400)
    check("future To refused", post(to_dt=(today + datetime.timedelta(days=5)).isoformat()).status_code == 400)
    check("bad format refused", post(date_format="Q").status_code == 400)
    check("company required", post(rig_company_name="").status_code == 400)

    r = post(date_format="M", from_dt="2015-03-17", to_dt="2016-05-02")
    m = r.json() if r.status_code == 201 else {}
    check("Month: From -> first of month, To -> last of month", (m.get("from_dt"), m.get("to_dt")) == ("2015-03-01", "2016-05-31"), r.content[:200])
    check("Month: experience from the stored dates (14 months)", (m.get("exp_years"), m.get("exp_months")) == (1, 2), (m.get("exp_years"), m.get("exp_months")))
    check("Month: To may be the same month as From", post(date_format="M", from_dt="2015-03-01", to_dt="2015-03-20").status_code == 201)
    this_m = today.replace(day=1)
    check("Month: running to this month is allowed", post(date_format="M", from_dt=(this_m - datetime.timedelta(days=270)).isoformat(), to_dt=this_m.isoformat()).status_code == 201)
    check("Month: a later month refused", post(date_format="M", from_dt="2015-05-01", to_dt=(this_m + datetime.timedelta(days=35)).isoformat()).status_code == 400)
    check("Month: To before From refused", post(date_format="M", from_dt="2015-05-01", to_dt="2015-03-20").status_code == 400)

    r = post(date_format="Y", from_dt="2010-06-06", to_dt="2012-09-09")
    y = r.json() if r.status_code == 201 else {}
    check("Year: stored as 1 January of each year", (y.get("from_dt"), y.get("to_dt")) == ("2010-01-01", "2012-01-01"), r.content[:200])
    check("Year: experience left blank", y.get("exp_years") is None and y.get("exp_months") is None)
    check("Year: same year allowed", post(date_format="Y", from_dt="2011-01-01", to_dt="2011-12-31").status_code == 201)
    check("Year: next year refused", post(date_format="Y", from_dt=f"{today.year + 1}-01-01", to_dt=f"{today.year + 1}-01-01").status_code == 400)

    r = post(date_format=None, from_dt=None, to_dt=None, exp_years=3, exp_months=4)
    t = r.json() if r.status_code == 201 else {}
    check("No dates: typed experience kept, format blank", r.status_code == 201 and (t.get("exp_years"), t.get("exp_months"), t.get("date_format")) == (3, 4, None), r.content[:200])
    check("No dates and no experience refused", post(date_format=None, from_dt=None, to_dt=None).status_code == 400)
    check("Months over 11 refused", post(date_format=None, from_dt=None, to_dt=None, exp_years=1, exp_months=12).status_code == 400)
    check("Years over 25 refused", post(date_format=None, from_dt=None, to_dt=None, exp_years=26, exp_months=0).status_code == 400)

    r = post(rig=rig.pk, rig_name="typed", rig_location="Mumbai High")
    g = r.json() if r.status_code == 201 else {}
    check("A chosen rig brings its name and subtype", g.get("rig_name") == rig.rig_name and g.get("rig_subtype") == rig.rig_subtype_id, r.content[:200])
    check("Free-text rig works without a rig", post(rig_name="Other Rig").json().get("rig_name") == "Other Rig")
    check("Rig location over 25 refused", post(rig_location="x" * 26).status_code == 400)

    # order
    ids = list(FsPrvRigEx.objects.filter(fs_emp=emp).order_by("display_order").values_list("pk", "display_order"))
    check("orders run 1..n", [o for _, o in ids] == list(range(1, len(ids) + 1)), ids)
    first, last = ids[0][0], ids[-1][0]
    n = len(ids)
    r = full.patch(f"{base}{first}/", {"display_order": n}, format="json")
    after = dict(FsPrvRigEx.objects.filter(fs_emp=emp).values_list("pk", "display_order"))
    check("change order swaps the two rows", r.status_code == 200 and after[first] == n and after[last] == 1, (r.content[:150], after))
    check("order out of range refused", full.patch(f"{base}{first}/", {"display_order": n + 5}, format="json").status_code == 400)

    # an old row saved again with the period untouched keeps its experience
    legacy = FsPrvRigEx.objects.create(fs_emp=emp, rig_company_name="Old Co", rank=rank, from_dt=datetime.date(2001, 1, 1), to_dt=datetime.date(2003, 1, 1), exp_years=7, exp_months=1,
                                       display_order=n + 1, cr_user_id=1, cr_dt=timezone.now())
    r = full.patch(f"{base}{legacy.pk}/", {"rig_location": "Goa", "date_format": None, "from_dt": "2001-01-01", "to_dt": "2003-01-01"}, format="json")
    legacy.refresh_from_db()
    check("legacy row saved again keeps its experience", r.status_code == 200 and (legacy.exp_years, legacy.exp_months) == (7, 1), r.content[:200])
    n += 1

    # locked employee, category limit
    if emp2:
        check("employee can't be changed", full.patch(f"{base}{first}/", {"fs_emp": emp2.pk}, format="json").status_code == 400)
    other_cat = MstFsCategory.objects.exclude(pk=emp.fs_category_id).first()
    if other_cat:
        outsider = client("pre_out", ("view", "add"), category=other_cat.pk)
        check("another FS category's employee not visible", outsider.get(f"{base}{first}/").status_code == 404)
        check("cannot add for another category's employee", outsider.post(base, body, format="json").status_code == 400)

    # delete renumbers
    mid = ids[1][0]
    check("delete works", full.delete(f"{base}{mid}/").status_code in (200, 204))
    left = list(FsPrvRigEx.objects.filter(fs_emp=emp).order_by("display_order").values_list("display_order", flat=True))
    check("the rest renumber 1..n", left == list(range(1, n)), left)

    # filters, search, export
    check("filter by format", all(x["date_format"] == "M" for x in full.get(f"{base}?fs_emp={emp.pk}&date_format=M").json()["results"]))
    check("search by company", full.get(f"{base}?search=Acme").json()["count"] >= 1)
    r = full.get(f"{base}export/?fs_emp={emp.pk}")
    check("export works with the export right", r.status_code == 200, r.status_code)
    check("export refused without the right", viewer.get(f"{base}export/").status_code == 403)


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
