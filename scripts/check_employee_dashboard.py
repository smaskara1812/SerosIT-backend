"""Checks Dashboards > Employee Dashboard (/api/hr/employee-dashboard/...): rights, the FS-category limit, every report's numbers against a direct count of the data,
the drill-down lists, the identity columns being limited to FS Employee page holders, and the Excel export.

    cd backend
    .venv/bin/python scripts/check_employee_dashboard.py

Read-only apart from test users, which are rolled back. Exits with status 1 if any check fails.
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

    from core.models import MstFinancialYear, MstFsCategory, MstFsEmployee, MstUser, MstUserFsCatgMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access
    from hr.models import FsEmpExitDtl
    from hr.views.employee_dashboard import AGE_BANDS, TENURE_BANDS, _band, years_between

    today = datetime.date.today()
    cats = list(MstFsCategory.objects.filter(pk__in=MstFsEmployee.objects.filter(fs_emp_active="Y").values("fs_category_id")).order_by("pk"))
    cat = cats[0]

    def client(login, keys, categories):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        for k, flags in keys.items():
            UserPermission.objects.create(user_id=mst.user_id, menu_key=k, can_view="view" in flags, can_export="export" in flags)
        for c in categories:
            MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=c, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1, cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    base = "/api/hr/employee-dashboard/"
    none = client("ed_none", {}, [cat.pk])
    viewer = client("ed_view", {"dashboards.employee": ("view",)}, [c.pk for c in cats])
    full = client("ed_full", {"dashboards.employee": ("view", "export"), "hr.fs_employee": ("view",)}, [c.pk for c in cats])
    one = client("ed_one", {"dashboards.employee": ("view", "export")}, [cat.pk])

    check("no right: refused", none.get(base + "options/").status_code == 403)
    check("view right opens options", viewer.get(base + "options/").status_code == 200)
    opts = viewer.get(base + "options/").json()
    check("options carry sections, categories, years and tiles", {"sections", "categories", "years", "tiles"} <= set(opts) and len(opts["categories"]) == len(cats))
    check("headline headcount equals active employees", opts["tiles"]["headcount"] == MstFsEmployee.objects.filter(fs_emp_active="Y", fs_category_id__in=[c.pk for c in cats]).count())
    check("limited user is offered only their category", [c["id"] for c in one.get(base + "options/").json()["categories"]] == [cat.pk])

    def report(client_, **q):
        from urllib.parse import urlencode
        return client_.get(base + "report/?" + urlencode(q))

    active = MstFsEmployee.objects.filter(fs_emp_active="Y", fs_category_id=cat.pk).select_related("rank")

    # Age and tenure: every band equals a direct count
    r = report(viewer, section="employee", report="age", category=cat.pk).json()
    check("age: grand total is the active headcount", r["grand_total"] == active.count(), f'{r["grand_total"]} vs {active.count()}')
    want = {b: 0 for b, _ in AGE_BANDS}
    for e in active:
        want[_band(AGE_BANDS, years_between(e.fs_emp_dob, today))] += 1
    got = {c["key"]: r["totals"][c["key"]] for c in r["columns"]}
    check("age: every band equals a direct count", got == want, f"{got} vs {want}")
    check("age: each row's total is the sum of its cells", all(row["total"] == sum(row["cells"].values()) for row in r["rows"]))
    r = report(viewer, section="employee", report="tenure", category=cat.pk).json()
    want = {b: 0 for b, _ in TENURE_BANDS}
    for e in active:
        want[_band(TENURE_BANDS, years_between(e.fs_emp_doj, today))] += 1
    check("tenure: every band equals a direct count", {c["key"]: r["totals"][c["key"]] for c in r["columns"]} == want)
    r = report(viewer, section="employee", report="rank", category=cat.pk).json()
    check("rank: one column, total is the headcount", len(r["columns"]) == 1 and not r["show_total"] and r["grand_total"] == active.count())
    check("rank: a row per rank in use", len(r["rows"]) == active.values("rank_id").distinct().count())
    r = report(viewer, section="employee", report="emp_type", category=cat.pk).json()
    check("employment type: grand total is the headcount", r["grand_total"] == active.count())
    r = report(viewer, section="employee", report="cost", category="all").json()
    check("cost centre: every active employee lands in a row (Unassigned if none)", r["grand_total"] == MstFsEmployee.objects.filter(fs_emp_active="Y", fs_category_id__in=[c.pk for c in cats]).count())

    # Attrition and exit
    fy = MstFinancialYear.objects.get(pk=opts["current_year"])
    prev = MstFinancialYear.objects.filter(fin_year_to__lt=fy.fin_year_from).order_by("-fin_year_to").first() or fy
    for year in (fy, prev):
        r = report(viewer, section="attrition", report="attrition", category=cat.pk, year=year.pk).json()
        left = MstFsEmployee.objects.filter(fs_category_id=cat.pk, fs_emp_dol__gte=year.fin_year_from, fs_emp_dol__lte=year.fin_year_to).count()
        joined = MstFsEmployee.objects.filter(fs_category_id=cat.pk, fs_emp_dol__isnull=True, fs_emp_doj__gte=year.fin_year_from, fs_emp_doj__lte=year.fin_year_to).count()
        check(f"attrition {year.fin_year_text}: Joined and Left equal direct counts", (r["totals"]["joined"], r["totals"]["left"]) == (joined, left), str(r["totals"]))
        x = report(viewer, section="exit", report="exit", category=cat.pk, year=year.pk).json()
        check(f"exit {year.fin_year_text}: total equals the leavers of the year (none dropped)", x["grand_total"] == left, f'{x["grand_total"]} vs {left}')
    r = report(viewer, section="attrition", report="attrition", category=cat.pk).status_code
    check("a year is required for attrition", r == 400)

    # Category limit
    other = next((c for c in cats if c.pk != cat.pk), None)
    if other:
        check("a category outside the person's mapping is refused", report(one, section="employee", report="rank", category=other.pk).status_code == 400)
        a = report(one, section="employee", report="rank", category="all").json()["grand_total"]
        check("'all' for a limited person counts only their category", a == active.count())
    check("unknown report refused", report(viewer, section="employee", report="nope").status_code == 400)

    # Drill-down
    age = report(viewer, section="employee", report="age", category=cat.pk).json()
    row = next(r_ for r_ in age["rows"] if r_["total"] >= 1)
    colkey = next(k for k, v in row["cells"].items() if v)
    from urllib.parse import urlencode
    p = viewer.get(base + "people/?" + urlencode({"section": "employee", "report": "age", "category": cat.pk, "row": row["key"], "col": colkey})).json()
    check("drill-down count equals the number clicked", p["count"] == row["cells"][colkey] and len(p["rows"]) == p["count"], f'{p["count"]} vs {row["cells"][colkey]}')
    check("drill-down has an Age column", "Age" in p["columns"])
    check("without the FS Employee right: no passport, CDC or phone", not ({"Passport No.", "CDC No.", "Tel. No."} & set(p["columns"])))
    f = full.get(base + "people/?" + urlencode({"section": "employee", "report": "age", "category": cat.pk, "row": row["key"], "col": colkey})).json()
    check("with the FS Employee right: identity columns present", {"Passport No.", "CDC No.", "Tel. No."} <= set(f["columns"]) and f["can_open_employee"])
    whole = viewer.get(base + "people/?" + urlencode({"section": "employee", "report": "age", "category": cat.pk, "row": "__all__", "col": "total"})).json()
    check("drill-down of the grand total is everyone", whole["count"] == active.count())
    ex = viewer.get(base + "people/?" + urlencode({"section": "exit", "report": "exit", "category": cat.pk, "year": prev.pk, "row": "__all__", "col": "total"})).json()
    check("exit drill-down shows the leaving reason", "Leaving reason" in ex["columns"] and all(r_["Leaving reason"] for r_ in ex["rows"]))

    # Overview (the first tab)
    ov = viewer.get(base + "overview/?" + urlencode({"category": cat.pk, "year": prev.pk})).json()
    check("overview headcount equals active employees", ov["headcount"] == active.count(), str(ov.get("headcount")))
    check("overview age bands add up to the headcount", sum(b["value"] for b in ov["age"]) == active.count())
    check("overview months add up to the year's joined and left", sum(m["joined"] for m in ov["months"]) == ov["moved"]["joined"] and sum(m["left"] for m in ov["months"]) == ov["moved"]["left"], str(ov["moved"]))
    check("overview names four flags", [f["key"] for f in ov["flags"]] == ["senior", "new", "nocc", "noreason"])
    check("overview without a right is refused", none.get(base + "overview/").status_code == 403)
    for f in ov["flags"]:
        pf = viewer.get(base + "people/?" + urlencode({"section": "employee", "report": "flags", "category": cat.pk, "year": prev.pk, "row": "__all__", "col": f["key"]})).json()
        check(f"flag '{f['key']}' drill-down matches its count", pf["count"] == f["value"], f'{pf["count"]} vs {f["value"]}')
    for kind in ("joined", "left"):
        pk_ = viewer.get(base + "people/?" + urlencode({"section": "attrition", "report": "trend", "category": cat.pk, "year": prev.pk, "row": "__all__", "col": kind})).json()
        check(f"'{kind}' headline drill-down matches its count, nobody twice", pk_["count"] == ov["moved"][kind] and len({r_["_id"] for r_ in pk_["rows"]}) == pk_["count"], f'{pk_["count"]} vs {ov["moved"][kind]}')
    mo = next((m for m in ov["months"] if m["joined"]), None)
    if mo:
        pm = viewer.get(base + "people/?" + urlencode({"section": "attrition", "report": "trend", "category": cat.pk, "year": prev.pk, "row": "__all__", "col": mo["key"] + ":joined"})).json()
        check("month drill-down matches the joined count", pm["count"] == mo["joined"], f'{pm["count"]} vs {mo["joined"]}')

    # Export
    check("export refused without the right", viewer.get(base + "export/?section=employee&report=rank").status_code == 403)
    e = one.get(base + "export/?section=employee&report=rank&category=" + str(cat.pk))
    check("export of the table works", e.status_code == 200 and "spreadsheet" in e["Content-Type"], e.status_code)
    e = one.get(base + "export/?" + urlencode({"section": "employee", "report": "age", "category": cat.pk, "row": row["key"], "col": colkey}))
    check("export of a drill-down list works", e.status_code == 200 and "spreadsheet" in e["Content-Type"])

    # Exit rows are the loaded legacy table
    check("leaving-reason rows are loaded", FsEmpExitDtl.objects.count() >= 2900, str(FsEmpExitDtl.objects.count()))


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
