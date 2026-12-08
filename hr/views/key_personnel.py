"""Rig Personnel > Key Personnel Schedule (NEW page; replaces the Key Personnel / Senior Crew sheets kept in Excel).

Each key person (superintendent, toolpusher, driller, chief mechanic, HSE officer ...) has a schedule of his own on a rig: on sign and off sign dates, usually 21 days
on and 21 days off, some longer. These do not follow the crew group rotation. Two people of one designation usually relieve each other: when one signs off the other
signs on. The page plans a person's schedule from a first on date, the hitch and the number of rotations; with a relief person chosen, both are saved in one go
(the relief starts one hitch later, so the two alternate). Rules:
  - the person is an active employee; the hitch is 1 to 120 days; 1 to 30 rotations at a time
  - a person cannot be on the same rig twice at once (nor planned over rows that already exist)
  - deleting removes a person's rows that end on or after a date
A person sees only the employees of the FS categories mapped to them.
"""

import re
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core import audit as _audit
from core.models import MstFsEmployee, MstRig
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.models import KeyPersonnelSchedule

ENTITY_KEY = "hr.key_personnel"
DEFAULT_HITCH = 21
RUNNING_OUT_DAYS = 60  # a person whose planned dates end within this many days is flagged
MAX_ROTATIONS = 30
PEOPLE_PAGE = 40  # people sent per request to the picker; it asks for the next page as the list is scrolled


def _name(e):
    return " ".join(x for x in (e.fs_emp_fname, e.fs_emp_mname, e.fs_emp_lname) if x)


def _fmt(d):
    return d.strftime("%d/%m/%Y")


def _date(value, field, errors, label):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except (TypeError, ValueError):
        errors[field] = f"Enter a valid {label}."
        return None


def _int(value, field, errors, label, lo, hi):
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = None
    if n is None or not lo <= n <= hi:
        errors[field] = f"{label} must be a whole number from {lo} to {hi}."
        return None
    return n


def schedule(first_on, hitch, count, offset_hitches=0):
    """[(on, off)]: one row per rotation, a full cycle (on + off) apart; offset_hitches shifts the start (1 = one hitch later, for the relief)."""
    start = first_on + timedelta(days=hitch * offset_hitches)
    return [(start + timedelta(days=2 * hitch * k), start + timedelta(days=2 * hitch * k + hitch)) for k in range(count)]


def _log(request, action_name, r, changes):
    _audit.record_action(request, action_name, ENTITY_KEY, r.pk, f"{_name(r.fs_emp)} · {r.rig.rig_name} · {r.designation} on {_fmt(r.on_dt)} off {_fmt(r.off_dt)}", changes, target=r)


class KeyPersonnelViewSet(viewsets.ViewSet):
    permission_classes = [HasMenuPermission]
    entity_key = ENTITY_KEY
    action_perm_overrides = {"options": "view", "people": "add", "rows": "view", "preview": "add", "remove_preview": "delete", "remove_from": "delete"}

    def _rows(self, request):
        qs = KeyPersonnelSchedule.objects.select_related("fs_emp", "rig")
        allowed = allowed_category_ids(request)
        return qs if allowed is None else qs.filter(fs_emp__fs_category_id__in=allowed)

    def list(self, request):
        """No rig: the rigs. With a rig: its key people, each with where they are now and how far their dates run."""
        today = timezone.now().date()
        rig_id = request.query_params.get("rig")
        if not rig_id:
            return Response({"rigs": [{"id": r.pk, "name": r.rig_name} for r in MstRig.objects.order_by("rig_name")]})
        try:
            rig = MstRig.objects.get(pk=rig_id)
        except (MstRig.DoesNotExist, ValueError):
            return Response({"rig": "Rig not found."}, status=400)
        rows = self._rows(request).filter(rig=rig, off_dt__gte=today - timedelta(days=60)).order_by("on_dt")
        people = {}
        for r in rows:
            p = people.setdefault(r.fs_emp_id, {"fs_emp": r.fs_emp_id, "name": _name(r.fs_emp), "staff_id": r.fs_emp.fs_emp_staff_id, "designation": r.designation, "rows": []})
            p["designation"] = r.designation
            p["rows"].append(r)
        out = []
        for p in people.values():
            rs = p.pop("rows")
            now = next((r for r in rs if r.on_dt <= today < r.off_dt), None)
            nxt = next((r for r in rs if r.on_dt > today), None)
            last = rs[-1]
            p.update({
                "on_now": bool(now), "on_until": now.off_dt.isoformat() if now else None, "next_on": nxt.on_dt.isoformat() if nxt else None, "next_off": nxt.off_dt.isoformat() if nxt else None,
                "last_off": last.off_dt.isoformat(), "hitch": (last.off_dt - last.on_dt).days, "future_rows": sum(1 for r in rs if r.on_dt > today),
                "running_out": last.off_dt < today + timedelta(days=RUNNING_OUT_DAYS),
            })
            out.append(p)
        order = {}
        for p in out:
            order.setdefault(p["designation"], len(order))
        out.sort(key=lambda p: (order[p["designation"]], p["name"]))
        return Response({"rig": {"id": rig.pk, "name": rig.rig_name}, "today": today.isoformat(), "running_out_days": RUNNING_OUT_DAYS, "people": out})

    @action(detail=False, methods=["get"])
    def options(self, request):
        designations = list(KeyPersonnelSchedule.objects.order_by("designation").values_list("designation", flat=True).distinct())
        return Response({"today": timezone.now().date().isoformat(), "default_hitch": DEFAULT_HITCH, "max_rotations": MAX_ROTATIONS, "designations": designations,
                         "rigs": [{"id": r.pk, "name": r.rig_name} for r in MstRig.objects.order_by("rig_name")]})

    @action(detail=False, methods=["get"])
    def people(self, request):
        """Active employees to choose from, a page at a time (offset). rig_only: people in a crew group of the rig now or with dates on it; key_only: leaves out the junior crew positions."""
        from django.db.models import Q

        from hr.models import CrewGrpDtl
        from hr.views.crew_roster import CREW_POSITIONS

        q = request.query_params
        offset = max(0, int(q.get("offset") or 0)) if str(q.get("offset") or "0").isdigit() else 0
        emps = MstFsEmployee.objects.filter(fs_emp_active="Y")
        allowed = allowed_category_ids(request)
        if allowed is not None:
            emps = emps.filter(fs_category_id__in=allowed)
        if q.get("rig_only") == "1" and q.get("rig"):
            on_rig = CrewGrpDtl.objects.filter(rig_id=q["rig"], crew_grp_to__isnull=True).values("fs_emp_id")
            planned = KeyPersonnelSchedule.objects.filter(rig_id=q["rig"]).values("fs_emp_id")
            emps = emps.filter(Q(pk__in=on_rig) | Q(pk__in=planned))
        if q.get("key_only") == "1":
            emps = emps.exclude(rank__rank_name__in=CREW_POSITIONS)
        for w in re.split(r"\s+", (q.get("q") or "").strip()):
            if w.isdigit():
                emps = emps.filter(fs_emp_staff_id=int(w))
            elif w:
                emps = emps.filter(Q(fs_emp_fname__icontains=w) | Q(fs_emp_lname__icontains=w))
        emps = emps.select_related("rank").order_by("fs_emp_lname", "fs_emp_fname", "pk")[offset:offset + PEOPLE_PAGE + 1]
        page = list(emps)
        more = len(page) > PEOPLE_PAGE
        page = page[:PEOPLE_PAGE]
        ids = [e.pk for e in page]
        today = timezone.now().date()
        groups = {r.fs_emp_id: r for r in CrewGrpDtl.objects.filter(fs_emp_id__in=ids, crew_grp_to__isnull=True).select_related("rig", "crew_grp")}
        key_rigs = {}
        for r in KeyPersonnelSchedule.objects.filter(fs_emp_id__in=ids, off_dt__gte=today).select_related("rig"):
            key_rigs.setdefault(r.fs_emp_id, set()).add(r.rig_id)
            key_rigs.setdefault(("n", r.fs_emp_id), {})[r.rig_id] = r.rig.rig_name
        out = []
        for e in page:
            g = groups.get(e.pk)
            out.append({"id": e.pk, "name": _name(e), "staff_id": e.fs_emp_staff_id, "rank_name": e.rank.rank_name,
                        "group_rig": g.rig.rig_name if g else None, "group_rig_id": g.rig_id if g else None, "group": g.crew_grp.crew_grp_name if g else None,
                        "key_rigs": sorted(key_rigs.get(("n", e.pk), {}).values())})
        return Response({"results": out, "more": more})

    @action(detail=False, methods=["get"])
    def rows(self, request):
        """One person's dates on a rig (from 30 days ago on)."""
        today = timezone.now().date()
        rs = self._rows(request).filter(rig_id=request.query_params.get("rig"), fs_emp_id=request.query_params.get("fs_emp"), off_dt__gte=today - timedelta(days=30)).order_by("on_dt")
        return Response([{"id": r.pk, "designation": r.designation, "on": r.on_dt.isoformat(), "off": r.off_dt.isoformat(), "days": (r.off_dt - r.on_dt).days, "now": r.on_dt <= today < r.off_dt} for r in rs])

    def _plan(self, request):
        d = request.data
        errors, warnings = {}, []
        try:
            rig = MstRig.objects.get(pk=d.get("rig"))
        except (MstRig.DoesNotExist, ValueError, TypeError):
            rig = None
            errors["rig"] = "Select the rig."
        first_on = _date(d.get("first_on"), "first_on", errors, "first on sign date")
        hitch = _int(d.get("hitch"), "hitch", errors, "Days on and off", 1, 120)
        count = _int(d.get("count"), "count", errors, "Number of rotations", 1, MAX_ROTATIONS)
        people = []  # (employee, designation, offset)

        def person(block, field, offset):
            if not block or not block.get("fs_emp"):
                errors[field] = "Choose the person."
                return
            try:
                e = MstFsEmployee.objects.get(pk=block["fs_emp"])
            except (MstFsEmployee.DoesNotExist, ValueError, TypeError):
                errors[field] = "Person not found."
                return
            allowed = allowed_category_ids(request)
            if allowed is not None and e.fs_category_id not in allowed:
                errors[field] = "Person not found."
            elif e.fs_emp_active != "Y":
                errors[field] = f"{_name(e)} is not an active employee."
            else:
                title = str(block.get("designation") or "").strip()[:60]
                if not title:
                    errors[field + "_designation"] = "Enter the designation, for example Toolpusher."
                people.append((e, title, offset))

        person({"fs_emp": d.get("fs_emp"), "designation": d.get("designation")}, "fs_emp", 0)
        relief = d.get("relief")
        if relief and relief.get("fs_emp"):
            person(relief, "relief", 1)
            if str(relief.get("fs_emp")) == str(d.get("fs_emp")):
                errors["relief"] = "The relief must be a different person."
        if errors:
            return None, errors, warnings
        plan = []
        for e, title, off in people:
            rows = schedule(first_on, hitch, count, off)
            clash = KeyPersonnelSchedule.objects.filter(fs_emp=e, rig=rig, on_dt__lt=rows[-1][1], off_dt__gt=rows[0][0]).order_by("on_dt").first()
            if clash:
                errors["fs_emp" if not off else "relief"] = f"{_name(e)} already has dates on this rig from {_fmt(clash.on_dt)} to {_fmt(clash.off_dt)}. Delete those first, or start after them."
            plan.append({"fs_emp": e.pk, "name": _name(e), "staff_id": e.fs_emp_staff_id, "designation": title, "rows": [{"on": a.isoformat(), "off": b.isoformat()} for a, b in rows]})
        if first_on and first_on < timezone.now().date() - timedelta(days=60):
            warnings.append("The first date is more than 60 days ago.")
        return ({"rig": rig, "plan": plan}, errors, warnings) if not errors else (None, errors, warnings)

    @action(detail=False, methods=["post"])
    def preview(self, request):
        res, errors, warnings = self._plan(request)
        if errors:
            return Response(errors, status=400)
        return Response({"plan": res["plan"], "warnings": warnings})

    def create(self, request):
        res, errors, warnings = self._plan(request)
        if errors:
            return Response(errors, status=400)
        uid, _n = _audit.current_user(request)
        now = timezone.now()
        made = []
        with transaction.atomic():
            for p in res["plan"]:
                for r in p["rows"]:
                    made.append(KeyPersonnelSchedule.objects.create(fs_emp_id=p["fs_emp"], rig=res["rig"], designation=p["designation"], on_dt=r["on"], off_dt=r["off"], cr_user_id=uid or 1, cr_dt=now))
        for r in made:
            r = KeyPersonnelSchedule.objects.select_related("fs_emp", "rig").get(pk=r.pk)
            _log(request, "create", r, {k: {"old": None, "new": v} for k, v in _audit.snapshot(r).items() if v not in (None, "")})
        return Response({"added": len(made), "people": len(res["plan"]), "warnings": warnings}, status=201)

    def _removal(self, request):
        errors = {}
        start = _date(request.data.get("from"), "from", errors, "date")
        rows = self._rows(request).filter(rig_id=request.data.get("rig"), fs_emp_id=request.data.get("fs_emp"), off_dt__gte=start) if start else None
        return start, rows, errors

    @action(detail=False, methods=["post"], url_path="remove-preview")
    def remove_preview(self, request):
        start, rows, errors = self._removal(request)
        if errors:
            return Response(errors, status=400)
        return Response({"count": rows.count()})

    @action(detail=False, methods=["post"], url_path="remove-from")
    def remove_from(self, request):
        """Delete one person's dates on a rig that end on or after a date."""
        start, rows, errors = self._removal(request)
        if errors:
            return Response(errors, status=400)
        rows = list(rows)
        if not rows:
            return Response({"_": "There are no dates to delete from that day."}, status=400)
        pres = [(_audit.before_delete(r), f"{_name(r.fs_emp)} · {r.rig.rig_name} · {r.designation} on {_fmt(r.on_dt)} off {_fmt(r.off_dt)}") for r in rows]
        with transaction.atomic():
            KeyPersonnelSchedule.objects.filter(pk__in=[r.pk for r in rows]).delete()
        for pre, label in pres:
            _audit.log_deleted(request, ENTITY_KEY, label, pre)
        return Response({"deleted": len(rows)})
