"""Rig Personnel > Crew Group Rotation (legacy page frmCrew_Grp_Rotation).

Plan a pair of crew groups taking turns on a rig: pick the rig, the group, the group that relieves it, the first crew change date and how many rotations,
check the schedule on screen, then save. Both groups get their rows in one go. Rules:
  - both groups belong to the chosen rig, are different, and have the same hitch (the Rig Crew Groups page holds the hitch)
  - a group that already has rotations keeps its relieving group (the pair cannot be changed halfway)
  - a group cannot be on the rig twice at the same time (legacy did not check; 90 old pairs overlap and are left as they are)
  - 1 to 60 rotations at a time
Deleting removes the pair's rotations that end on or after a date. A warning counts the service lines of the rig that sit on those dates; it never blocks.
The shift split (DON/NON/DOF/NOF) is worked out for display and not stored.
"""

from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core import audit as _audit
from core.models import MstCrewGrp, MstRig
from core.permissions import HasMenuPermission
from hr import crew_rotation as cr
from hr.models import CrewGrpRotation, ServiceDetails

ENTITY_KEY = "hr.crew_rotation"
ON_SERVICE = (3, 7)  # service type / subtype of "embark on the rig"
OFF_SERVICE = (4, 10)  # ... and of "disembark"
PAGE_SIZE = 50


class Problem(Exception):
    def __init__(self, errors):
        self.errors = errors


def _date(value, field, errors):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        errors[field] = "Enter a valid date."
        return None


def _fmt(d):
    return d.strftime("%d/%m/%Y")


def _row(r):
    return {
        "id": r.crew_grp_rotation_id,
        "rig": r.crew_grp.rig_id,
        "rig_name": r.crew_grp.rig.rig_name,
        "crew_grp": r.crew_grp_id,
        "crew_grp_name": r.crew_grp.crew_grp_name,
        "relieving_crew_grp": r.relieving_crew_grp_id,
        "relieving_crew_grp_name": r.relieving_crew_grp.crew_grp_name,
        "on": r.crew_grp_on_dt.isoformat(),
        "off": r.crew_grp_off_dt.isoformat(),
        "days": (r.crew_grp_off_dt - r.crew_grp_on_dt).days,
        "shifts": [{"from": a.isoformat(), "to": b.isoformat(), "code": c} for a, b, c in cr.shifts(r.crew_grp_on_dt, r.crew_grp_off_dt)],
    }


def _periods(rows):
    return [{"on": a.isoformat(), "off": b.isoformat(), "days": (b - a).days, "shifts": [{"from": x.isoformat(), "to": y.isoformat(), "code": c} for x, y, c in cr.shifts(a, b)]} for a, b in rows]


def _plan(data):
    """Validate a request body and work out the schedules. Returns the plan or raises Problem."""
    errors = {}
    group = rel = None
    try:
        group = MstCrewGrp.objects.select_related("rig").get(pk=data.get("crew_grp"))
    except (MstCrewGrp.DoesNotExist, ValueError, TypeError):
        errors["crew_grp"] = "Select the crew group."
    try:
        rel = MstCrewGrp.objects.select_related("rig").get(pk=data.get("relieving_crew_grp"))
    except (MstCrewGrp.DoesNotExist, ValueError, TypeError):
        errors["relieving_crew_grp"] = "Select the relieving crew group."
    first_on = _date(data.get("on"), "on", errors) if data.get("on") else None
    if not data.get("on"):
        errors["on"] = "Enter the crew change on date."
    try:
        count = int(data.get("rotations"))
    except (TypeError, ValueError):
        count = 0
    if not errors.get("rotations") and not 1 <= count <= cr.MAX_ROTATIONS:
        errors["rotations"] = f"Enter a number of rotations from 1 to {cr.MAX_ROTATIONS}."
    if errors:
        raise Problem(errors)

    if group.pk == rel.pk:
        errors["relieving_crew_grp"] = "A crew group cannot relieve itself."
    elif group.rig_id != rel.rig_id:
        errors["relieving_crew_grp"] = f"The relieving group must be a crew group of {group.rig.rig_name}."
    elif group.hitch != rel.hitch:
        errors["relieving_crew_grp"] = f"The two groups need the same hitch: {group.crew_grp_name} has {group.hitch} days, {rel.crew_grp_name} has {rel.hitch}. Correct it on the Rig Crew Groups page."
    if not errors:
        paired = CrewGrpRotation.objects.filter(crew_grp=group).exclude(relieving_crew_grp=rel).select_related("relieving_crew_grp").order_by("-crew_grp_on_dt").first()
        if paired:
            errors["relieving_crew_grp"] = f"{group.crew_grp_name} is already paired with {paired.relieving_crew_grp.crew_grp_name} on this rig."
        else:
            other = CrewGrpRotation.objects.filter(crew_grp=rel).exclude(relieving_crew_grp=group).select_related("relieving_crew_grp").order_by("-crew_grp_on_dt").first()
            if other:
                errors["relieving_crew_grp"] = f"{rel.crew_grp_name} is already paired with {other.relieving_crew_grp.crew_grp_name} on this rig."
    if errors:
        raise Problem(errors)

    g_rows, r_rows = cr.pair_schedules(first_on, group.hitch, count)
    conflicts = []
    for grp, rows in ((group, g_rows), (rel, r_rows)):
        existing = list(CrewGrpRotation.objects.filter(crew_grp=grp, crew_grp_on_dt__lt=rows[-1][1], crew_grp_off_dt__gt=rows[0][0]))
        for a, b in rows:
            for e in existing:
                if cr.overlaps(a, b, e.crew_grp_on_dt, e.crew_grp_off_dt):
                    conflicts.append(f"{grp.crew_grp_name} is already on the rig {_fmt(e.crew_grp_on_dt)} to {_fmt(e.crew_grp_off_dt)}, which overlaps {_fmt(a)} to {_fmt(b)}.")
    if conflicts:
        raise Problem({"conflicts": conflicts[:10], "conflict_count": len(conflicts), "_": "This schedule overlaps rotations already saved."})

    warnings = []
    today = timezone.now().date()
    if first_on < today:
        warnings.append(f"The first crew change date {_fmt(first_on)} is in the past.")
    return {"group": group, "rel": rel, "g_rows": g_rows, "r_rows": r_rows, "warnings": warnings}


def _service_lines(rig_id, rows):
    """How many service lines of the rig (embark on an on date, disembark on an off date) sit on these rotations' dates."""
    ons = {r.crew_grp_on_dt for r in rows}
    offs = {r.crew_grp_off_dt for r in rows}
    base = ServiceDetails.objects.filter(rig_id=rig_id)
    return (
        base.filter(serv_type_id=ON_SERVICE[0], serv_subtype_id=ON_SERVICE[1], serv_subtype_from__in=ons).count()
        + base.filter(serv_type_id=OFF_SERVICE[0], serv_subtype_id=OFF_SERVICE[1], serv_subtype_from__in=offs).count()
    )


class CrewRotationViewSet(viewsets.ViewSet):
    permission_classes = [HasMenuPermission]
    entity_key = ENTITY_KEY
    action_perm_overrides = {"pairs": "view", "preview": "add", "next_date": "add", "options": "view", "remove_preview": "delete", "remove_from": "delete"}

    def list(self, request):
        q = request.query_params
        rows = CrewGrpRotation.objects.select_related("crew_grp__rig", "relieving_crew_grp")
        if q.get("rig"):
            rows = rows.filter(crew_grp__rig_id=q["rig"])
        if q.get("crew_grp"):
            rows = rows.filter(crew_grp_id=q["crew_grp"])
        errors = {}
        d_from = _date(q["date_from"], "date_from", errors) if q.get("date_from") else None
        d_to = _date(q["date_to"], "date_to", errors) if q.get("date_to") else None
        if errors:
            return Response(errors, status=400)
        if d_from:
            rows = rows.filter(crew_grp_off_dt__gte=d_from)
        if d_to:
            rows = rows.filter(crew_grp_on_dt__lte=d_to)
        total = rows.count()
        try:
            offset = max(int(q.get("offset", 0)), 0)
        except ValueError:
            offset = 0
        page = rows.order_by("-crew_grp_on_dt", "crew_grp__rig__rig_name", "crew_grp__crew_grp_name")[offset : offset + PAGE_SIZE]
        return Response({"count": total, "page_size": PAGE_SIZE, "results": [_row(r) for r in page]})

    @action(detail=False, methods=["get"])
    def options(self, request):
        """Rigs that have crew groups, each with its groups and hitches."""
        groups = {}
        for g in MstCrewGrp.objects.all().order_by("crew_grp_name"):
            groups.setdefault(g.rig_id, []).append({"id": g.crew_grp_id, "name": g.crew_grp_name, "hitch": g.hitch})
        rigs = MstRig.objects.filter(pk__in=groups.keys()).order_by("rig_name")
        return Response({"max_rotations": cr.MAX_ROTATIONS, "rigs": [{"id": r.rig_id, "name": r.rig_name, "active": r.rig_active == "Y", "groups": groups[r.rig_id]} for r in rigs]})

    @action(detail=False, methods=["get"])
    def pairs(self, request):
        """One entry per pair of crew groups: who is on the rig now, who is next and when, and how far ahead the dates are planned."""
        today = timezone.now().date()
        soon = today + timedelta(days=cr.RUNNING_OUT_DAYS)
        latest, ends, rows_now = {}, {}, {}
        for r in CrewGrpRotation.objects.select_related("crew_grp__rig", "relieving_crew_grp").order_by("crew_grp_id", "-crew_grp_off_dt"):
            latest.setdefault(r.crew_grp_id, r)
            if r.crew_grp_off_dt >= today:
                rows_now.setdefault(r.crew_grp_id, []).append(r)
        pairs = {}
        for gid, r in latest.items():
            key = tuple(sorted((gid, r.relieving_crew_grp_id)))
            p = pairs.setdefault(key, {"rig": r.crew_grp.rig, "groups": {}})
            p["groups"][gid] = r.crew_grp.crew_grp_name
            p["groups"].setdefault(r.relieving_crew_grp_id, r.relieving_crew_grp.crew_grp_name)
            ends[key] = max(ends.get(key, r.crew_grp_off_dt), r.crew_grp_off_dt)
        out = []
        for key, p in pairs.items():
            future = sorted((x for gid in key for x in rows_now.get(gid, [])), key=lambda x: x.crew_grp_on_dt)
            on_now = next((x for x in future if x.crew_grp_on_dt <= today < x.crew_grp_off_dt), None)
            nxt = next((x for x in future if x.crew_grp_on_dt > today), None)
            until = ends[key]
            out.append({
                "rig": p["rig"].rig_id, "rig_name": p["rig"].rig_name, "rig_active": p["rig"].rig_active == "Y",
                "groups": [{"id": gid, "name": p["groups"].get(gid, "")} for gid in key],
                "on_now": {"group": on_now.crew_grp.crew_grp_name, "group_id": on_now.crew_grp_id, "until": on_now.crew_grp_off_dt.isoformat()} if on_now else None,
                "next": {"group": nxt.crew_grp.crew_grp_name, "on": nxt.crew_grp_on_dt.isoformat(), "days": (nxt.crew_grp_on_dt - today).days} if nxt else None,
                "planned_until": until.isoformat(),
                "state": "ended" if until <= today else "soon" if until <= soon else "ok",
            })
        out.sort(key=lambda x: (not x["rig_active"], x["rig_name"], x["groups"][0]["name"]))
        return Response({"today": today.isoformat(), "running_out_days": cr.RUNNING_OUT_DAYS, "pairs": out})

    @action(detail=False, methods=["get"], url_path="next-date")
    def next_date(self, request):
        """Where a group's schedule continues: the next change date (last off date + hitch) and the group it is paired with, if any."""
        try:
            group = MstCrewGrp.objects.get(pk=request.query_params.get("crew_grp"))
        except (MstCrewGrp.DoesNotExist, ValueError):
            return Response({"next_on": None, "relieving_crew_grp": None})
        last = CrewGrpRotation.objects.filter(crew_grp=group).order_by("-crew_grp_off_dt").first()
        if not last:
            return Response({"next_on": None, "relieving_crew_grp": None, "hitch": group.hitch})
        return Response({"next_on": (last.crew_grp_off_dt + timedelta(days=group.hitch)).isoformat(), "relieving_crew_grp": last.relieving_crew_grp_id, "hitch": group.hitch, "last_off": last.crew_grp_off_dt.isoformat()})

    @action(detail=False, methods=["post"])
    def preview(self, request):
        try:
            plan = _plan(request.data)
        except Problem as p:
            return Response(p.errors, status=400)
        return Response({"hitch": plan["group"].hitch, "group": {"name": plan["group"].crew_grp_name, "rotations": _periods(plan["g_rows"])}, "relieving": {"name": plan["rel"].crew_grp_name, "rotations": _periods(plan["r_rows"])}, "warnings": plan["warnings"]})

    def create(self, request):
        try:
            plan = _plan(request.data)
        except Problem as p:
            return Response(p.errors, status=400)
        uid, _name = _audit.current_user(request)
        now = timezone.now()
        group, rel = plan["group"], plan["rel"]
        made = []
        with transaction.atomic():
            for me, other, rows in ((group, rel, plan["g_rows"]), (rel, group, plan["r_rows"])):
                for on, off in rows:
                    made.append(CrewGrpRotation.objects.create(crew_grp=me, relieving_crew_grp=other, crew_grp_on_dt=on, crew_grp_off_dt=off, cr_user_id=uid or 1, cr_dt=now))
        for r in made:
            label = f"{group.rig.rig_name} · {r.crew_grp.crew_grp_name} on {_fmt(r.crew_grp_on_dt)} off {_fmt(r.crew_grp_off_dt)}"
            snap = _audit.snapshot(r)
            _audit.record_action(request, "create", ENTITY_KEY, r.pk, label, {k: {"old": None, "new": v} for k, v in snap.items() if v not in (None, "")}, target=r)
        return Response({"created": len(made), "rig_name": group.rig.rig_name}, status=201)

    def _removal(self, request):
        errors = {}
        try:
            group = MstCrewGrp.objects.select_related("rig").get(pk=request.data.get("crew_grp"))
        except (MstCrewGrp.DoesNotExist, ValueError, TypeError):
            raise Problem({"crew_grp": "Select the crew group."})
        from_dt = _date(request.data.get("from"), "from", errors) if request.data.get("from") else None
        if not request.data.get("from"):
            errors["from"] = "Enter the date to delete from."
        if errors:
            raise Problem(errors)
        mine = CrewGrpRotation.objects.filter(crew_grp=group, crew_grp_off_dt__gte=from_dt)
        partners = {r.relieving_crew_grp_id for r in mine}
        rows = CrewGrpRotation.objects.filter(crew_grp_off_dt__gte=from_dt).filter(crew_grp=group) | CrewGrpRotation.objects.filter(crew_grp_off_dt__gte=from_dt, crew_grp_id__in=partners, relieving_crew_grp=group)
        return group, from_dt, rows.select_related("crew_grp__rig", "relieving_crew_grp").order_by("crew_grp_on_dt")

    @action(detail=False, methods=["post"], url_path="remove-preview")
    def remove_preview(self, request):
        try:
            group, from_dt, rows = self._removal(request)
        except Problem as p:
            return Response(p.errors, status=400)
        rows = list(rows)
        return Response({"count": len(rows), "groups": sorted({r.crew_grp.crew_grp_name for r in rows}), "service_lines": _service_lines(group.rig_id, rows) if rows else 0})

    @action(detail=False, methods=["post"], url_path="remove-from")
    def remove_from(self, request):
        try:
            group, from_dt, rows = self._removal(request)
        except Problem as p:
            return Response(p.errors, status=400)
        rows = list(rows)
        if not rows:
            return Response({"error": "There are no rotations to delete from that date."}, status=400)
        pres = [(r, _audit.before_delete(r), f"{group.rig.rig_name} · {r.crew_grp.crew_grp_name} on {_fmt(r.crew_grp_on_dt)} off {_fmt(r.crew_grp_off_dt)}") for r in rows]
        with transaction.atomic():
            CrewGrpRotation.objects.filter(pk__in=[r.pk for r in rows]).delete()
        for _r, pre, label in pres:
            _audit.log_deleted(request, ENTITY_KEY, label, pre)
        return Response({"deleted": len(rows)})
