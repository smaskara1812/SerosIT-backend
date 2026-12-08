"""Rig Personnel > Crew Roster: the crew schedule sheet people keep in Excel (EE01 Crew Schedule, Current Crew Roaster EE-05), made from the system.

Pick a rig. Crews are the rig's crew groups that have members today. Rows are positions (ranks), columns are crews, each cell is the person in that position with
their staff code, name and mobile number; under the crews are their on and off dates from Crew Group Rotation. Positions of the usual crew come first in the order
of the Excel sheets; every other position (the key staff) follows under "Other staff". The key personnel have schedules of their own in Excel (one person each, 21 days
or more) that do not follow the crew rotation, so only their crew group is shown here. Excel download in the same layout. A person sees only the employees of
the FS categories mapped to them.
"""

from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core import audit as _audit
from core.models import MstCrewGrp, MstRig
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.models import CrewGrpDtl, CrewGrpRotation

ENTITY_KEY = "hr.crew_roster"
DATES_SHOWN = 12  # rotations listed under each crew, as many as the Excel sheet shows
# The positions of the usual crew, in the order of the Excel sheets, under the names the system uses for them (Excel's Rig Electrician is the system's Electrician or Senior Electrician, Fitter Mechanic is Mechanic).
CREW_POSITIONS = ["Assistant Driller", "Derrickman", "Floorman", "Roustabout", "Mechanic IC", "Mechanic", "Pump Mechanic", "Electrician", "Senior Electrician", "Assistant Electrician", "Trainee Electrician", "Welder", "Gas Logger"]


def _fmt(d):
    return d.strftime("%d/%m/%Y")


def build(request, rig_id):
    rig = MstRig.objects.get(pk=rig_id)
    today = timezone.now().date()
    rows = CrewGrpDtl.objects.filter(rig=rig, crew_grp_to__isnull=True, fs_emp__fs_emp_active="Y").select_related("fs_emp__rank", "crew_grp")
    allowed = allowed_category_ids(request)
    if allowed is not None:
        rows = rows.filter(fs_emp__fs_category_id__in=allowed)
    members = {}
    for r in rows:
        members.setdefault(r.crew_grp_id, []).append(r)
    groups = sorted(MstCrewGrp.objects.filter(pk__in=members.keys()), key=lambda g: g.crew_grp_name)
    crews = []
    for g in groups:
        rot = list(CrewGrpRotation.objects.filter(crew_grp=g, crew_grp_off_dt__gte=today).order_by("crew_grp_on_dt")[:DATES_SHOWN])
        now = next((x for x in rot if x.crew_grp_on_dt <= today < x.crew_grp_off_dt), None)
        crews.append({"id": g.pk, "name": g.crew_grp_name, "hitch": g.hitch, "count": len(members[g.pk]), "on_rig_now": bool(now), "dates": [{"on": x.crew_grp_on_dt.isoformat(), "off": x.crew_grp_off_dt.isoformat()} for x in rot]})

    def cell(r):
        e = r.fs_emp
        return {"id": e.pk, "staff_id": e.fs_emp_staff_id, "name": str(e), "phone": e.fs_emp_mobile_no or ""}

    ranks = {}
    for g in groups:
        for r in members[g.pk]:
            ranks.setdefault(r.fs_emp.rank_id, r.fs_emp.rank)
    order = {n.lower(): i for i, n in enumerate(CREW_POSITIONS)}

    def key(rank):
        i = order.get(rank.rank_name.lower())
        return (0, i, "") if i is not None else (1, rank.rank_order, rank.rank_name)

    sections = {"crew": [], "other": []}
    for rank in sorted(ranks.values(), key=key):
        per = {g.pk: sorted((r for r in members[g.pk] if r.fs_emp.rank_id == rank.rank_id), key=lambda r: (r.fs_emp.fs_emp_lname, r.fs_emp.fs_emp_fname or "")) for g in groups}
        slots = max((len(v) for v in per.values()), default=0)
        sections["crew" if order.get(rank.rank_name.lower()) is not None else "other"].append({
            "position": rank.rank_name,
            "slots": [{str(g.pk): (cell(per[g.pk][i]) if i < len(per[g.pk]) else None) for g in groups} for i in range(slots)],
        })
    return {"rig": {"id": rig.pk, "name": rig.rig_name}, "today": today.isoformat(), "crews": crews, "crew_positions": sections["crew"], "other_positions": sections["other"]}


class CrewRosterViewSet(viewsets.ViewSet):
    permission_classes = [HasMenuPermission]
    entity_key = ENTITY_KEY

    def _rig(self, request):
        try:
            return int(request.query_params.get("rig"))
        except (TypeError, ValueError):
            return None

    def list(self, request):
        """The rigs that have anyone in a crew group today, or one rig's roster with ?rig=."""
        rid = self._rig(request)
        if rid:
            if not MstRig.objects.filter(pk=rid).exists():
                return Response({"rig": "Rig not found."}, status=404)
            return Response(build(request, rid))
        ids = CrewGrpDtl.objects.filter(crew_grp_to__isnull=True, fs_emp__fs_emp_active="Y").values_list("rig_id", flat=True).distinct()
        return Response({"rigs": [{"id": r.pk, "name": r.rig_name} for r in MstRig.objects.filter(pk__in=ids).order_by("rig_name")]})

    @action(detail=False, methods=["get"])
    def export(self, request):
        rid = self._rig(request)
        if not rid or not MstRig.objects.filter(pk=rid).exists():
            return Response({"rig": "Pick a rig."}, status=400)
        data = build(request, rid)
        wb = Workbook()
        ws = wb.active
        ws.title = "Crew Roster"
        thin = Side(style="thin", color="B0B0B0")
        box = Border(left=thin, right=thin, top=thin, bottom=thin)
        head = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
        crews = data["crews"]
        width = 2 + 3 * len(crews)
        ws.cell(row=1, column=1, value=f"CREW ROSTER - {data['rig']['name']} (as on {_fmt(timezone.now().date())})").font = Font(bold=True, size=13)
        r = 3
        ws.cell(row=r, column=1, value="Sl. No.")
        ws.cell(row=r, column=2, value="Position")
        for i, c in enumerate(crews):
            ws.cell(row=r, column=3 + 3 * i, value=f"CREW {c['name']}")
        for col in range(1, width + 1):
            ws.cell(row=r, column=col).font = Font(bold=True)
            ws.cell(row=r, column=col).fill = head
        r += 1
        ws.cell(row=r, column=2, value="Designation")
        for i in range(len(crews)):
            for j, t in enumerate(("Staff code", "Name", "Mobile")):
                ws.cell(row=r, column=3 + 3 * i + j, value=t)
        for col in range(1, width + 1):
            ws.cell(row=r, column=col).font = Font(bold=True)
            ws.cell(row=r, column=col).fill = head
        r += 1
        n = 0
        for title, block in (("", data["crew_positions"]), ("OTHER STAFF", data["other_positions"])):
            if title and block:
                ws.cell(row=r, column=1, value=title).font = Font(bold=True)
                r += 1
            for pos in block:
                for slot in pos["slots"]:
                    n += 1
                    ws.cell(row=r, column=1, value=n)
                    ws.cell(row=r, column=2, value=pos["position"])
                    for i, c in enumerate(crews):
                        p = slot.get(str(c["id"]))
                        if p:
                            ws.cell(row=r, column=3 + 3 * i, value=p["staff_id"])
                            ws.cell(row=r, column=4 + 3 * i, value=p["name"])
                            ws.cell(row=r, column=5 + 3 * i, value=p["phone"])
                    r += 1
        r += 1
        ws.cell(row=r, column=2, value="ON SIGN / OFF SIGN").font = Font(bold=True)
        for i in range(len(crews)):
            ws.cell(row=r, column=3 + 3 * i, value="ON SIGN").font = Font(bold=True)
            ws.cell(row=r, column=4 + 3 * i, value="OFF SIGN").font = Font(bold=True)
        r += 1
        for k in range(max((len(c["dates"]) for c in crews), default=0)):
            for i, c in enumerate(crews):
                if k < len(c["dates"]):
                    ws.cell(row=r, column=3 + 3 * i, value=_to_date(c["dates"][k]["on"])).number_format = "DD/MM/YYYY"
                    ws.cell(row=r, column=4 + 3 * i, value=_to_date(c["dates"][k]["off"])).number_format = "DD/MM/YYYY"
            r += 1
        for row in ws.iter_rows(min_row=3, max_row=r - 1, min_col=1, max_col=width):
            for cell in row:
                if cell.value is not None:
                    cell.border = box
                    cell.alignment = Alignment(vertical="center")
        for col in range(1, width + 1):
            ws.column_dimensions[get_column_letter(col)].width = 8 if col == 1 else 22 if col == 2 or (col - 2) % 3 == 2 else 12
        buf = BytesIO()
        wb.save(buf)
        _audit.record_action(request, "export", ENTITY_KEY, 0, f"Crew roster of {data['rig']['name']}", None)
        resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="crew-roster-{data["rig"]["name"].replace(" ", "-")}.xlsx"'
        return resp


def _to_date(iso):
    from datetime import date

    return date.fromisoformat(iso)
