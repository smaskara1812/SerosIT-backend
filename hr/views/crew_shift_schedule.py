"""Rig Personnel > Crew Shift Schedule (legacy page rfrmCrew_Shift_Schedule, procedure Prc_Qry_Crew_Shift_Schedule): on a chosen date, which crew is in which shift on
each rig. Shifts are DON (day on), NON (night on), DOF (day off) and NOF (night off); a crew's shift on the date is worked out from its rotation dates
(hr.crew_rotation.shifts), as the Crew Group Rotation page shows it. Rows are ranks; each cell is the number of people of that rank in the shift (Employee Count) or
their names (Employee Name); both are sent, the page switches between them, the Excel file takes ?type=. A crew with people but no rotation covering the date is listed
in its own "No shift on this date" column. Ranks are those held on the date (the service line, else the employee's rank). Key personnel who have a Key Personnel
Schedule on the rig do not follow the crew rotation: they are left out of the shift columns and shown in their own block with their on and off dates.
Differences from legacy (decided 8 Dec 2026): the page shows the report on screen (legacy: Excel only), only ranks with people are rows unless ?empty=1, a total row per
rig, rigs are not hidden when they have no rotation (they say so), and rig access is the user's rig mapping (nobody mapped = every rig). A person sees only the employees of
the FS categories mapped to them."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core import audit as _audit
from core.dashboard_access import get_accessible_rig_ids
from core.models import MstCrewGrp, MstFsEmployee, MstRig
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.crew_rotation import shifts as shift_split
from hr.models import CrewGrpDtl, CrewGrpRotation, KeyPersonnelSchedule, ServiceDetails
from hr.views.crew_roster import CREW_POSITIONS

ENTITY_KEY = "hr.crew_shift_schedule"
CODES = ["DON", "NON", "DOF", "NOF"]
MAX_RIGS = 40


def _fmt(d):
    return d.strftime("%d/%m/%Y")


def _parse_date(text):
    try:
        return datetime.strptime(text or "", "%Y-%m-%d").date()
    except ValueError:
        return None


def group_code(rotations, day):
    """The shift (DON, NON, DOF, NOF) of one crew on `day` from its rotation rows [(on, off)], or None when no row covers the day."""
    for on, off in rotations:
        for start, end, code in shift_split(on, off):
            if start <= day <= end:
                return code
    return None


def _rank_key(rank):
    order = {n.lower(): i for i, n in enumerate(CREW_POSITIONS)}
    i = order.get(rank.rank_name.lower())
    return (0, i, "") if i is not None else (1, rank.rank_order, rank.rank_name)


def build(request, rig_ids, day, show_empty=False):
    allowed_cat = allowed_category_ids(request)
    rigs = list(MstRig.objects.filter(pk__in=rig_ids).order_by("rig_name"))
    out = []
    for rig in rigs:
        groups = {g.pk: g for g in MstCrewGrp.objects.filter(rig=rig)}
        rows = CrewGrpDtl.objects.filter(rig=rig, crew_grp_from__lte=day, fs_emp__fs_emp_active="Y").select_related("fs_emp__rank")
        rows = [r for r in rows if r.crew_grp_to is None or r.crew_grp_to >= day]
        if allowed_cat is not None:
            rows = [r for r in rows if r.fs_emp.fs_category_id in allowed_cat]
        key_rows = list(KeyPersonnelSchedule.objects.filter(rig=rig, on_dt__lte=day, off_dt__gt=day).select_related("fs_emp"))
        if allowed_cat is not None:
            key_rows = [k for k in key_rows if k.fs_emp.fs_category_id in allowed_cat]
        on_own_schedule = set(KeyPersonnelSchedule.objects.filter(rig=rig).values_list("fs_emp_id", flat=True))  # has a schedule of their own on this rig: shown in the key block, not in the crew shifts
        rows = [r for r in rows if r.fs_emp_id not in on_own_schedule]
        for g in MstCrewGrp.objects.filter(pk__in={r.crew_grp_id for r in rows} - set(groups)):  # a membership row can name a group of another rig (data from legacy)
            groups[g.pk] = g
        emp_ids = {r.fs_emp_id for r in rows}
        rank_on_day = {}
        for s in ServiceDetails.objects.filter(fs_emp_id__in=emp_ids, serv_subtype_from__lte=day).select_related("rank").order_by("serv_subtype_from"):
            if s.serv_subtype_to is None or s.serv_subtype_to >= day:
                rank_on_day[s.fs_emp_id] = s.rank
        rotations = defaultdict(list)
        for r in CrewGrpRotation.objects.filter(crew_grp__in=groups.keys(), crew_grp_on_dt__lte=day, crew_grp_off_dt__gte=day - timedelta(days=130)):
            rotations[r.crew_grp_id].append((r.crew_grp_on_dt, r.crew_grp_off_dt))
        by_group = defaultdict(list)
        for r in rows:
            by_group[r.crew_grp_id].append(r)
        code_of = {gid: group_code(rotations.get(gid, []), day) for gid in by_group}
        columns = []
        for code in CODES + [None]:
            names = sorted({groups[g].crew_grp_name for g, c in code_of.items() if c == code})
            if code is None and not names:
                continue
            columns.append({"code": code or "NONE", "label": (f"{code} - ({', '.join(names)})" if names else code) if code else f"No shift on this date ({', '.join(names)})", "groups": names})
        cells = defaultdict(lambda: defaultdict(list))
        ranks = {}
        for r in rows:
            rank = rank_on_day.get(r.fs_emp_id) or r.fs_emp.rank
            ranks[rank.rank_id] = rank
            code = code_of.get(r.crew_grp_id) or "NONE"
            cells[rank.rank_id][code].append(str(r.fs_emp))
        if show_empty:
            emp = MstFsEmployee.objects.filter(fs_emp_active="Y")
            if allowed_cat is not None:
                emp = emp.filter(fs_category_id__in=allowed_cat)
            for e in emp.select_related("rank").distinct():
                ranks.setdefault(e.rank_id, e.rank)
        table = []
        totals = defaultdict(int)
        for rank in sorted(ranks.values(), key=_rank_key):
            row = {"rank": rank.rank_name, "cells": {}}
            for c in columns:
                names = sorted(cells[rank.rank_id].get(c["code"], []))
                row["cells"][c["code"]] = {"count": len(names), "names": names}
                totals[c["code"]] += len(names)
            table.append(row)
        out.append({
            "id": rig.pk, "name": rig.rig_name, "columns": columns, "rows": table, "totals": dict(totals), "people": len(rows),
            "has_rotation": bool(rotations), "key": sorted(({"name": str(k.fs_emp), "staff_id": k.fs_emp.fs_emp_staff_id, "designation": k.designation, "on": k.on_dt.isoformat(), "off": k.off_dt.isoformat()} for k in key_rows), key=lambda x: (x["designation"], x["name"])),
        })
    return out


class CrewShiftScheduleViewSet(viewsets.ViewSet):
    permission_classes = [HasMenuPermission]
    entity_key = ENTITY_KEY

    def _rigs_allowed(self, request):
        ids = set(CrewGrpDtl.objects.filter(crew_grp_to__isnull=True, fs_emp__fs_emp_active="Y").values_list("rig_id", flat=True))
        mine = get_accessible_rig_ids(request)
        return ids if mine is None else ids & set(mine)

    def _params(self, request):
        day = _parse_date(request.query_params.get("date"))
        if day is None:
            return None, None, "Enter the as-on date."
        wanted = [int(x) for x in (request.query_params.get("rigs") or "").split(",") if x.strip().isdigit()]
        allowed = self._rigs_allowed(request)
        rigs = [r for r in wanted if r in allowed]
        if not rigs:
            return None, None, "Select at least one rig."
        if len(rigs) > MAX_RIGS:
            return None, None, f"Select at most {MAX_RIGS} rigs."
        return day, rigs, ""

    def list(self, request):
        """Without ?date= the rigs to pick from and today's date; with ?date= and ?rigs=1,2 the report."""
        if not request.query_params.get("date"):
            allowed = self._rigs_allowed(request)
            return Response({"today": timezone.now().date().isoformat(), "rigs": [{"id": r.pk, "name": r.rig_name} for r in MstRig.objects.filter(pk__in=allowed).order_by("rig_name")]})
        day, rigs, err = self._params(request)
        if err:
            return Response({"detail": err}, status=400)
        return Response({"date": day.isoformat(), "rigs": build(request, rigs, day, request.query_params.get("empty") == "1")})

    @action(detail=False, methods=["get"])
    def export(self, request):
        day, rigs, err = self._params(request)
        if err:
            return Response({"detail": err}, status=400)
        names_mode = request.query_params.get("type") == "name"
        data = build(request, rigs, day, request.query_params.get("empty") == "1")
        wb = Workbook()
        ws = wb.active
        ws.title = "Crew Shift Details"
        thin = Side(style="thin", color="B0B0B0")
        box = Border(left=thin, right=thin, top=thin, bottom=thin)
        band = PatternFill(start_color="FBD9B8", end_color="FBD9B8", fill_type="solid")
        head = PatternFill(start_color="FDEBD5", end_color="FDEBD5", fill_type="solid")
        ws.cell(row=1, column=1, value="Crew Shift Details").font = Font(bold=True, size=14)
        ws.cell(row=2, column=1, value=f"SerosIS Report Date: {_fmt(timezone.now().date())}").font = Font(bold=True)
        ws.cell(row=3, column=1, value=f"As on date : {_fmt(day)}").font = Font(bold=True)
        r = 5
        widest = 2
        for rig in data:
            cols = rig["columns"]
            widest = max(widest, 1 + len(cols))
            ws.cell(row=r, column=1, value=rig["name"]).font = Font(bold=True)
            for c in range(1, 2 + len(cols)):
                ws.cell(row=r, column=c).fill = band
            r += 1
            if not cols:
                ws.cell(row=r, column=1, value="Nobody is in a crew group on this date.")
                r += 2
                continue
            ws.cell(row=r, column=1, value="Rank")
            for i, c in enumerate(cols):
                ws.cell(row=r, column=2 + i, value=c["label"])
            for c in range(1, 2 + len(cols)):
                cell = ws.cell(row=r, column=c)
                cell.font, cell.fill, cell.border, cell.alignment = Font(bold=True), head, box, Alignment(horizontal="center", vertical="center", wrap_text=True)
            r += 1
            for row in rig["rows"]:
                ws.cell(row=r, column=1, value=row["rank"])
                for i, c in enumerate(cols):
                    cell = row["cells"][c["code"]]
                    if names_mode:
                        ws.cell(row=r, column=2 + i, value="\n".join(cell["names"]) or None)
                    else:
                        ws.cell(row=r, column=2 + i, value=cell["count"] or None)
                for c in range(1, 2 + len(cols)):
                    ws.cell(row=r, column=c).border = box
                    ws.cell(row=r, column=c).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                r += 1
            if not names_mode:
                ws.cell(row=r, column=1, value="Total").font = Font(bold=True)
                for i, c in enumerate(cols):
                    ws.cell(row=r, column=2 + i, value=rig["totals"].get(c["code"], 0)).font = Font(bold=True)
                for c in range(1, 2 + len(cols)):
                    ws.cell(row=r, column=c).border = box
                    ws.cell(row=r, column=c).alignment = Alignment(horizontal="center")
                r += 1
            if rig["key"]:
                r += 1
                ws.cell(row=r, column=1, value="Key personnel on the rig on this date").font = Font(bold=True)
                r += 1
                for k in rig["key"]:
                    ws.cell(row=r, column=1, value=k["designation"])
                    ws.cell(row=r, column=2, value=f"{k['name']} ({k['staff_id']})")
                    ws.cell(row=r, column=3, value=f"on {_fmt(date.fromisoformat(k['on']))}, off {_fmt(date.fromisoformat(k['off']))}")
                    r += 1
            r += 2
        ws.column_dimensions["A"].width = 30
        for i in range(2, widest + 3):
            ws.column_dimensions[chr(64 + i)].width = 32 if names_mode else 20
        buf = BytesIO()
        wb.save(buf)
        _audit.record_action(request, "export", ENTITY_KEY, 0, f"Crew shift schedule {_fmt(day)}: {', '.join(r['name'] for r in data)}"[:200], None)
        resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="crew-shift-details-{day.isoformat()}.xlsx"'
        return resp
