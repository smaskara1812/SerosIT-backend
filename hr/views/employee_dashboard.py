"""Dashboards > Employee Dashboard (legacy MIS page dfrmMIS): headcount, attrition and exit reports of FS employees, with drill-down to the people behind
every number and an Excel export.

Sections and reports (all rows are ranks unless said otherwise):
  employee   age      active employees by age band
             rank     active employees per rank
             tenure   active employees by completed years since joining
             emp_type active employees by employment type
             cost     active employees per current cost centre (rows are cost centres)
  attrition  per financial year: Joined (joined in the year and still here, as in the legacy report) and Left (left in the year)
  exit       per financial year: leavers by leaving reason (leavers with no reason on file are counted as "Not recorded")

A person sees only the FS categories mapped to them. Names, staff id, rank and dates are in every drill-down; passport, CDC and phone are added only for a person
who can open the FS Employee page. Cost Centre Wise CTC is NOT here: it needs the legacy salary calculation, which is not available.
"""

from datetime import date

from django.db.models import Min, Q
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import MstFinancialYear, MstFsCategory, MstFsEmployee
from core.permissions import HasMenuPermission, get_user_access
from core.training_group import allowed_category_ids
from core.xlsx_export import build_xlsx_response
from hr.models import FsEmpExitDtl, FsEmpToCcMapping

ENTITY_KEY = "dashboards.employee"
EMPLOYEE_PAGE_KEY = "hr.fs_employee"

SECTIONS = {
    "employee": {
        "label": "Employee",
        "reports": [
            ("age", "Age profile"),
            ("rank", "Rank wise"),
            ("tenure", "Tenure profile"),
            ("emp_type", "Employment type"),
            ("cost", "Cost centre wise"),
        ],
    },
    "attrition": {"label": "Attrition", "reports": [("attrition", "Joined and left")]},
    "exit": {"label": "Exit analysis", "reports": [("exit", "Leaving reasons")]},
}
NEEDS_YEAR = {"attrition", "exit", "trend"}
EXTRA_REPORTS = {"flags", "trend"}  # used by the overview charts for drill-down only
SENIOR_AGE = 58
TITLES = {
    "age": "Age profile of employees",
    "rank": "Rank wise employees",
    "tenure": "Tenure profile of employees",
    "emp_type": "Employment type of employees",
    "cost": "Cost centre wise employees",
    "attrition": "Employees joined and left",
    "exit": "Exit analysis by leaving reason",
    "flags": "Worth a look",
    "trend": "Joined and left by month",
}
AGE_BANDS = [("<20", lambda a: a < 20), ("20-30", lambda a: 20 <= a <= 30), ("31-40", lambda a: 31 <= a <= 40), ("41-50", lambda a: 41 <= a <= 50), ("51-60", lambda a: 51 <= a <= 60), (">60", lambda a: a > 60)]
TENURE_BANDS = [("<=3", lambda y: y <= 3), ("4-5", lambda y: 4 <= y <= 5), ("6-10", lambda y: 6 <= y <= 10), ("11-15", lambda y: 11 <= y <= 15), ("16-20", lambda y: 16 <= y <= 20), (">20", lambda y: y > 20)]
TOTAL = "total"
ALL_ROWS = "__all__"
UNASSIGNED = "none"


class BadRequest(Exception):
    pass


def years_between(start, end):
    """Completed years from start to end."""
    return end.year - start.year - ((end.month, end.day) < (start.month, start.day))


def _band(bands, value):
    for label, test in bands:
        if test(value):
            return label
    return bands[-1][0]


def _scope(request):
    """Validated request parameters -> dict(section, report, category, year)."""
    p = request.query_params
    section = p.get("section", "employee")
    if section not in SECTIONS:
        raise BadRequest("Unknown section.")
    report = p.get("report") or SECTIONS[section]["reports"][0][0]
    if report not in dict(SECTIONS[section]["reports"]) and report not in EXTRA_REPORTS:
        raise BadRequest("Unknown report.")
    allowed = allowed_category_ids(request)
    categories = MstFsCategory.objects.all()
    if allowed is not None:
        categories = categories.filter(pk__in=allowed)
    ids = list(categories.values_list("pk", flat=True))
    category = p.get("category") or ""
    if category in ("", "all"):
        chosen = ids
    elif category.isdigit() and int(category) in ids:
        chosen = [int(category)]
    else:
        raise BadRequest("You can't see that category.")
    year = MstFinancialYear.objects.filter(pk=p.get("year")).first() if (p.get("year") or "").isdigit() else None
    if report in NEEDS_YEAR and year is None:
        raise BadRequest("Choose a financial year.")
    return {"section": section, "report": report, "categories": chosen, "category": category or "all", "year": year}


def _rank_order(category_ids):
    """rank id -> position, from the category-to-rank mapping (a rank repeats there, so the lowest order wins)."""
    from core.models import FsCatgToRankMapping

    rows = FsCatgToRankMapping.objects.filter(fs_category_id__in=category_ids).values("rank_id").annotate(o=Min("rank_order"))
    return {r["rank_id"]: (r["o"] if r["o"] is not None else 9999) for r in rows}


def _base(sc, today):
    """The employees a report looks at."""
    qs = MstFsEmployee.objects.filter(fs_category_id__in=sc["categories"]).select_related("rank", "fs_category", "emp_type")
    report, year = sc["report"], sc["year"]
    if report in ("age", "rank", "tenure", "emp_type", "cost"):
        return qs.filter(fs_emp_active="Y")
    if report == "trend":
        return qs.filter(Q(fs_emp_doj__gte=year.fin_year_from, fs_emp_doj__lte=year.fin_year_to) | Q(fs_emp_dol__gte=year.fin_year_from, fs_emp_dol__lte=year.fin_year_to))
    if report == "flags":
        return qs.filter(fs_emp_active="Y")
    if report == "attrition":
        return qs.filter(
            Q(fs_emp_dol__isnull=True, fs_emp_doj__gte=year.fin_year_from, fs_emp_doj__lte=year.fin_year_to)
            | Q(fs_emp_dol__gte=year.fin_year_from, fs_emp_dol__lte=year.fin_year_to)
        )
    return qs.filter(fs_emp_dol__gte=year.fin_year_from, fs_emp_dol__lte=year.fin_year_to)  # exit


def _classify(sc, today):
    """Yields (employee, row_key, row_label, col_key) and returns the column list [(key, label)] (None = filled from what is found)."""
    report = sc["report"]
    emps = list(_base(sc, today))
    order = _rank_order(sc["categories"])
    out = []
    columns = None
    if report in ("flags", "trend"):
        order_key = lambda key, label: (order.get(int(key), 9999), label)
        if report == "trend":
            y = sc["year"]
            for e in emps:
                if y.fin_year_from <= e.fs_emp_doj <= y.fin_year_to:
                    out.append((e, str(e.rank_id), e.rank.rank_name, f"{e.fs_emp_doj:%Y-%m}:joined"))
                if e.fs_emp_dol and y.fin_year_from <= e.fs_emp_dol <= y.fin_year_to:
                    out.append((e, str(e.rank_id), e.rank.rank_name, f"{e.fs_emp_dol:%Y-%m}:left"))
            return out, [], order_key
        open_cc = set(FsEmpToCcMapping.objects.filter(fs_emp_id__in=[e.pk for e in emps], mapping_to__isnull=True).values_list("fs_emp_id", flat=True))
        for e in emps:
            rk, rl = str(e.rank_id), e.rank.rank_name
            if years_between(e.fs_emp_dob, today) >= SENIOR_AGE:
                out.append((e, rk, rl, "senior"))
            if years_between(e.fs_emp_doj, today) < 1:
                out.append((e, rk, rl, "new"))
            if e.pk not in open_cc:
                out.append((e, rk, rl, "nocc"))
        if sc["year"]:
            y = sc["year"]
            leavers = MstFsEmployee.objects.filter(fs_category_id__in=sc["categories"], fs_emp_dol__gte=y.fin_year_from, fs_emp_dol__lte=y.fin_year_to).select_related("rank", "fs_category", "emp_type")
            have = set(FsEmpExitDtl.objects.filter(fs_emp_id__in=[e.pk for e in leavers]).values_list("fs_emp_id", flat=True))
            out += [(e, str(e.rank_id), e.rank.rank_name, "noreason") for e in leavers if e.pk not in have]
        return out, [], order_key
    if report == "cost":
        current = {}
        for m in FsEmpToCcMapping.objects.filter(fs_emp_id__in=[e.pk for e in emps], mapping_to__isnull=True).select_related("cost_centre").order_by("mapping_from", "pk"):
            current[m.fs_emp_id] = m.cost_centre  # the latest open mapping wins
        for e in emps:
            cc = current.get(e.pk)
            out.append((e, str(cc.cost_centre_id) if cc else UNASSIGNED, cc.cost_centre_name if cc else "Unassigned", TOTAL))
        columns = [(TOTAL, "Total")]
        rows_sort = lambda key, label: (key == UNASSIGNED, label)
    else:
        rows_sort = lambda key, label: (order.get(int(key), 9999), label)
        exits = {}
        if report == "exit":
            exits = {x.fs_emp_id: x for x in FsEmpExitDtl.objects.filter(fs_emp_id__in=[e.pk for e in emps]).select_related("leaving_reason")}
        for e in emps:
            rk, rl = str(e.rank_id), e.rank.rank_name
            if report == "age":
                col = _band(AGE_BANDS, years_between(e.fs_emp_dob, today))
            elif report == "tenure":
                col = _band(TENURE_BANDS, years_between(e.fs_emp_doj, today))
            elif report == "emp_type":
                col = str(e.emp_type_id)
            elif report == "attrition":
                col = "left" if e.fs_emp_dol else "joined"
            elif report == "exit":
                x = exits.get(e.pk)
                col = str(x.leaving_reason_id) if x else "none"
            else:
                col = TOTAL
            out.append((e, rk, rl, col))
        if report == "age":
            columns = [(b[0], b[0]) for b in AGE_BANDS]
        elif report == "tenure":
            columns = [(b[0], b[0]) for b in TENURE_BANDS]
        elif report == "rank":
            columns = [(TOTAL, "Total")]
        elif report == "attrition":
            columns = [("joined", "Joined"), ("left", "Left")]
        elif report == "emp_type":
            names = {e.emp_type_id: e.emp_type.emp_type_name for e, *_ in out}
            columns = [(str(k), names[k]) for k in sorted(names)]
        elif report == "exit":
            from core.models import MstLeavingReason

            names = dict(MstLeavingReason.objects.values_list("leaving_reason_id", "leaving_reason"))
            found = sorted({c for *_, c in out if c != "none"}, key=int)
            columns = [(c, names.get(int(c), c)) for c in found]
            if any(c == "none" for *_, c in out):
                columns.append(("none", "Not recorded"))
    return out, columns, rows_sort


def build_report(request):
    sc = _scope(request)
    today = timezone.now().date()
    items, columns, rows_sort = _classify(sc, today)
    rows = {}
    for _e, rk, rl, ck in items:
        r = rows.setdefault(rk, {"key": rk, "label": rl, "cells": {}})
        r["cells"][ck] = r["cells"].get(ck, 0) + 1
    keys = [c[0] for c in columns]
    for r in rows.values():
        r["total"] = sum(r["cells"].values())
    ordered = sorted(rows.values(), key=lambda r: rows_sort(r["key"], r["label"]))
    totals = {k: sum(r["cells"].get(k, 0) for r in ordered) for k in keys}
    one_col = len(keys) == 1
    return sc, today, {
        "title": TITLES[sc["report"]],
        "row_header": "Cost centre" if sc["report"] == "cost" else "Rank",
        "columns": [{"key": k, "label": l} for k, l in columns],
        "show_total": not one_col,
        "rows": ordered,
        "totals": totals,
        "grand_total": sum(totals.values()),
        "as_of": today.isoformat(),
        "year": sc["year"].fin_year_text if sc["year"] else None,
    }


def _may_see_identity(request):
    access = get_user_access(request)
    return access["is_admin"] or bool(access["perms"].get(EMPLOYEE_PAGE_KEY, {}).get("view"))


def _fmt(d):
    return d.strftime("%d/%m/%Y") if d else ""


def people_rows(request):
    """The drill-down: (title, columns, rows) for ?row= and ?col= (a row of ALL_ROWS or a col of 'total' means every one)."""
    sc = _scope(request)
    today = timezone.now().date()
    items, columns, _sort = _classify(sc, today)
    row, col = request.query_params.get("row", ALL_ROWS), request.query_params.get("col", TOTAL)
    # On the month-by-month drill a person who joined and left in the same year is two entries; "joined" / "left" alone mean every month of that kind.
    kind = col if sc["report"] == "trend" and col in ("joined", "left") else None
    picked = [i for i in items if (row == ALL_ROWS or i[1] == row) and (col == TOTAL or i[3] == col or (kind and i[3].endswith(":" + kind)))]
    seen = set()
    picked = [i for i in picked if not (i[0].pk in seen or seen.add(i[0].pk))]
    report, ident = sc["report"], _may_see_identity(request)
    cols = ["Name", "Staff Id", "Category", "Rank", "Date of joining"]
    if report == "age":
        cols.insert(1, "Age")
    if report == "tenure":
        cols.insert(1, "Tenure")
    if report == "flags":
        cols[1:1] = ["Age", "Tenure"]
    if report in ("attrition", "exit", "trend") or (report == "flags" and col == "noreason"):
        cols.append("Date of leaving")
    if report == "exit":
        cols.append("Leaving reason")
    if ident:
        cols += ["Passport No.", "CDC No.", "Tel. No."]
    reasons = {}
    if report == "exit":
        reasons = {x.fs_emp_id: x for x in FsEmpExitDtl.objects.filter(fs_emp_id__in=[i[0].pk for i in picked]).select_related("leaving_reason", "leaving_reason_dtl")}
    out = []
    for e, *_ in sorted(picked, key=lambda i: (i[0].fs_emp_lname or "", i[0].fs_emp_fname or "", i[0].pk)):
        line = {"Name": str(e), "Staff Id": e.fs_emp_staff_id, "Category": e.fs_category.fs_category_name, "Rank": e.rank.rank_name, "Date of joining": _fmt(e.fs_emp_doj)}
        if report in ("age", "flags"):
            line["Age"] = f"{years_between(e.fs_emp_dob, today)} y"
        if report in ("tenure", "flags"):
            line["Tenure"] = f"{years_between(e.fs_emp_doj, today)} y"
        if report in ("attrition", "exit", "trend", "flags"):
            line["Date of leaving"] = _fmt(e.fs_emp_dol)
        if report == "exit":
            x = reasons.get(e.pk)
            line["Leaving reason"] = f"{x.leaving_reason.leaving_reason} - {x.leaving_reason_dtl.leaving_reason_dtl}" if x else "Not recorded"
        if ident:
            line.update({"Passport No.": e.pp_no, "CDC No.": e.cdc_no, "Tel. No.": e.fs_emp_tel_no})
        line["_id"] = e.pk
        out.append(line)
    return sc, cols, out


class _Base(APIView):
    permission_classes = [HasMenuPermission]
    entity_key = ENTITY_KEY

    def handle_exception(self, exc):
        if isinstance(exc, BadRequest):
            return Response({"error": str(exc)}, status=400)
        return super().handle_exception(exc)


class EmployeeDashboardOptionsView(_Base):
    """What the pickers offer, plus the headline tiles. Only the categories mapped to the person."""

    def get(self, request):
        today = timezone.now().date()
        allowed = allowed_category_ids(request)
        cats = MstFsCategory.objects.all().order_by("pk")
        if allowed is not None:
            cats = cats.filter(pk__in=allowed)
        cats = list(cats)
        ids = [c.pk for c in cats]
        years = list(MstFinancialYear.objects.order_by("-fin_year_from"))
        current = next((y for y in years if y.fin_year_from <= today <= y.fin_year_to), years[0] if years else None)
        emps = MstFsEmployee.objects.filter(fs_category_id__in=ids)
        tiles = {"headcount": emps.filter(fs_emp_active="Y").count(), "by_category": [{"id": c.pk, "name": c.fs_category_name, "count": emps.filter(fs_emp_active="Y", fs_category_id=c.pk).count()} for c in cats]}
        if current:
            tiles["joined"] = emps.filter(fs_emp_doj__gte=current.fin_year_from, fs_emp_doj__lte=current.fin_year_to).count()
            tiles["left"] = emps.filter(fs_emp_dol__gte=current.fin_year_from, fs_emp_dol__lte=current.fin_year_to).count()
            tiles["year"] = current.fin_year_text
        return Response(
            {
                "sections": [{"key": k, "label": s["label"], "reports": [{"key": r, "label": l} for r, l in s["reports"]]} for k, s in SECTIONS.items()],
                "categories": [{"id": c.pk, "name": c.fs_category_name} for c in cats],
                "years": [{"id": y.pk, "text": y.fin_year_text} for y in years],
                "current_year": current.pk if current else None,
                "tiles": tiles,
                "can_see_identity": _may_see_identity(request),
            }
        )


def _month_starts(year, today):
    """First days of each month of the financial year, up to the current month for the running year."""
    d, out = date(year.fin_year_from.year, year.fin_year_from.month, 1), []
    while d <= year.fin_year_to and d <= today:
        out.append(d)
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return out


class EmployeeDashboardOverviewView(_Base):
    """Everything the overview tab draws, in one call: headline numbers, distributions, the monthly movement of the year and a few things worth a look."""

    def get(self, request):
        today = timezone.now().date()
        sc = _scope(request)
        years = list(MstFinancialYear.objects.order_by("-fin_year_from"))
        year = sc["year"] or next((y for y in years if y.fin_year_from <= today <= y.fin_year_to), years[0] if years else None)
        prev = next((y for y in years if y.fin_year_to < year.fin_year_from), None)
        sc = {**sc, "year": year}
        ids = sc["categories"]
        emps = MstFsEmployee.objects.filter(fs_category_id__in=ids)

        def totals(report):
            items, columns, _ = _classify({**sc, "report": report}, today)
            counts = {}
            for *_x, ck in items:
                counts[ck] = counts.get(ck, 0) + 1
            return [{"key": k, "label": l, "value": counts.get(k, 0)} for k, l in columns]

        def by_row(report, limit):
            items, _c, _s = _classify({**sc, "report": report}, today)
            rows = {}
            for _e, rk, rl, _ck in items:
                rows.setdefault(rk, {"key": rk, "label": rl, "value": 0})["value"] += 1
            ranked = sorted(rows.values(), key=lambda r: (-r["value"], r["label"]))
            return ranked[:limit], len(ranked)

        active = emps.filter(fs_emp_active="Y")
        headcount = active.count()
        cats = {c.pk: c.fs_category_name for c in MstFsCategory.objects.filter(pk__in=ids)}
        by_cat = [{"id": k, "name": cats[k], "count": active.filter(fs_category_id=k).count()} for k in sorted(cats)]

        def moved(y):
            if y is None:
                return None
            j = emps.filter(fs_emp_doj__gte=y.fin_year_from, fs_emp_doj__lte=y.fin_year_to).count()
            l = emps.filter(fs_emp_dol__gte=y.fin_year_from, fs_emp_dol__lte=y.fin_year_to).count()
            return {"joined": j, "left": l}

        now_moves, prev_moves = moved(year), moved(prev)
        months = []
        window = emps.filter(Q(fs_emp_doj__gte=year.fin_year_from, fs_emp_doj__lte=year.fin_year_to) | Q(fs_emp_dol__gte=year.fin_year_from, fs_emp_dol__lte=year.fin_year_to))
        joined_by, left_by = {}, {}
        for e in window.only("fs_emp_doj", "fs_emp_dol"):
            if year.fin_year_from <= e.fs_emp_doj <= year.fin_year_to:
                joined_by[e.fs_emp_doj.strftime("%Y-%m")] = joined_by.get(e.fs_emp_doj.strftime("%Y-%m"), 0) + 1
            if e.fs_emp_dol and year.fin_year_from <= e.fs_emp_dol <= year.fin_year_to:
                left_by[e.fs_emp_dol.strftime("%Y-%m")] = left_by.get(e.fs_emp_dol.strftime("%Y-%m"), 0) + 1
        for m in _month_starts(year, today):
            key = m.strftime("%Y-%m")
            months.append({"key": key, "label": m.strftime("%b %y"), "joined": joined_by.get(key, 0), "left": left_by.get(key, 0)})

        exits = totals("exit")
        ranks, rank_count = by_row("rank", 12)
        costs, cost_count = by_row("cost", 12)
        items, _c, _s = _classify({**sc, "report": "flags"}, today)
        flag_counts = {}
        for *_x, ck in items:
            flag_counts[ck] = flag_counts.get(ck, 0) + 1
        return Response(
            {
                "year": {"id": year.pk, "text": year.fin_year_text},
                "previous_year": prev.fin_year_text if prev else None,
                "headcount": headcount,
                "by_category": by_cat,
                "moved": now_moves,
                "moved_previous": prev_moves,
                "exit_rate": round(now_moves["left"] * 100 / headcount, 1) if headcount else None,
                "age": totals("age"),
                "tenure": totals("tenure"),
                "emp_type": totals("emp_type"),
                "ranks": ranks,
                "rank_count": rank_count,
                "costs": costs,
                "cost_count": cost_count,
                "months": months,
                "exits": exits,
                "flags": [
                    {"key": "senior", "label": f"Aged {SENIOR_AGE} or over", "value": flag_counts.get("senior", 0)},
                    {"key": "new", "label": "Under one year in service", "value": flag_counts.get("new", 0)},
                    {"key": "nocc", "label": "No cost centre", "value": flag_counts.get("nocc", 0)},
                    {"key": "noreason", "label": "Left without a reason on file", "value": flag_counts.get("noreason", 0)},
                ],
                "as_of": today.isoformat(),
            }
        )


class EmployeeDashboardReportView(_Base):
    def get(self, request):
        _sc, _today, data = build_report(request)
        return Response(data)


class EmployeeDashboardPeopleView(_Base):
    def get(self, request):
        _sc, cols, rows = people_rows(request)
        return Response({"columns": cols, "rows": rows, "count": len(rows), "can_open_employee": _may_see_identity(request)})


class EmployeeDashboardExportView(_Base):
    """The table on screen as Excel, or - with ?row= - the list of people behind one number."""

    action = "export"

    def get(self, request):
        if "row" in request.query_params:
            sc, cols, rows = people_rows(request)
            header = [f"{TITLES[sc['report']]} - people", f"As of {date.today().isoformat()}" + (f" - {sc['year'].fin_year_text}" if sc["year"] else "")]
            data = [[r.get(c) for c in cols] for r in rows]
            return build_xlsx_response(f"employee-dashboard-people-{date.today().isoformat()}.xlsx", "People", header, cols, data, wide_columns=(0,))
        sc, today, d = build_report(request)
        cols = [d["row_header"]] + [c["label"] for c in d["columns"]] + (["Total"] if d["show_total"] else [])
        rows = [[r["label"]] + [r["cells"].get(c["key"]) or None for c in d["columns"]] + ([r["total"]] if d["show_total"] else []) for r in d["rows"]]
        rows.append(["Total"] + [d["totals"][c["key"]] for c in d["columns"]] + ([d["grand_total"]] if d["show_total"] else []))
        header = [d["title"], f"As of {today.isoformat()}" + (f" - {d['year']}" if d["year"] else "")]
        return build_xlsx_response(f"employee-dashboard-{sc['report']}-{today.isoformat()}.xlsx", "Employee Dashboard", header, cols, rows, wide_columns=(0,), bold_last_row=True)
