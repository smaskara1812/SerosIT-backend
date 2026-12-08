"""Rig Personnel > Crew Group Mapping (legacy page frmCrew_Grp_Dtl, table Crew_Grp_Dtl): which crew group of a rig each employee works in, from which date.

Legacy rules kept: rig, crew group and employee are required; the from date is not in the future; a closing (to) date is not before the from date and not in the
future; an employee already in a group (no to date) cannot be added again; the legacy Update only closes a row. Added here: several employees in one go, a Move
that closes the old row the day before the new one starts (the convention of the 2,655 old moves), a clash check against closed rows, and a list of open memberships
of people who have already left. A person sees only the employees of the FS categories mapped to them.
"""

from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core import audit as _audit
from core.models import MstCrewGrp, MstFsEmployee, MstRig
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.models import CrewGrpDtl

ENTITY_KEY = "hr.crew_mapping"
PAGE_SIZE = 50
MAX_PEOPLE = 100


def _d(value, field, errors, label):
    if not value:
        errors[field] = f"Enter the {label}."
        return None
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        errors[field] = f"Invalid {label}."
        return None


def _fmt(d):
    return d.strftime("%d/%m/%Y")


def _name(e):
    return str(e)


def _row(r):
    e = r.fs_emp
    return {
        "id": r.crew_grp_dtl_id, "fs_emp": r.fs_emp_id, "name": _name(e), "staff_id": e.fs_emp_staff_id, "rank_name": e.rank.rank_name, "emp_active": e.fs_emp_active == "Y",
        "rig": r.rig_id, "rig_name": r.rig.rig_name, "crew_grp": r.crew_grp_id, "crew_grp_name": r.crew_grp.crew_grp_name,
        "from": r.crew_grp_from.isoformat(), "to": r.crew_grp_to.isoformat() if r.crew_grp_to else None,
    }


def _scoped(request, qs):
    allowed = allowed_category_ids(request)
    return qs if allowed is None else qs.filter(fs_emp__fs_category_id__in=allowed)


def _log(request, action_name, r, changes):
    label = f"{_name(r.fs_emp)} · {r.rig.rig_name} {r.crew_grp.crew_grp_name} from {_fmt(r.crew_grp_from)}"
    _audit.record_action(request, action_name, ENTITY_KEY, r.pk, label, changes, target=r)


def _created(request, r):
    _log(request, "create", r, {k: {"old": None, "new": v} for k, v in _audit.snapshot(r).items() if v not in (None, "")})


def _updated(request, r, old):
    new = _audit.snapshot(r)
    diff = {k: {"old": old.get(k), "new": v} for k, v in new.items() if old.get(k) != v}
    _log(request, "update", r, diff or None)


class CrewMappingViewSet(viewsets.ViewSet):
    permission_classes = [HasMenuPermission]
    entity_key = ENTITY_KEY
    action_perm_overrides = {"options": "view", "candidates": "add", "resolve": "add", "move": "edit", "undo_move": "edit", "close": "edit", "cleanup": "view", "cleanup_close": "edit"}

    def _rows(self, request):
        return _scoped(request, CrewGrpDtl.objects.select_related("fs_emp__rank", "rig", "crew_grp"))

    def list(self, request):
        q = request.query_params
        rows = self._rows(request)
        if q.get("rig"):
            rows = rows.filter(rig_id=q["rig"])
        if q.get("crew_grp"):
            rows = rows.filter(crew_grp_id=q["crew_grp"])
        if q.get("state", "open") == "open":
            rows = rows.filter(crew_grp_to__isnull=True)
        text = (q.get("q") or "").strip()
        if text:
            cond = Q(fs_emp__fs_emp_fname__icontains=text) | Q(fs_emp__fs_emp_lname__icontains=text)
            if text.isdigit():
                cond |= Q(fs_emp__fs_emp_staff_id=int(text))
            rows = rows.filter(cond)
        total = rows.count()
        try:
            offset = max(int(q.get("offset", 0)), 0)
        except ValueError:
            offset = 0
        page = rows.order_by("rig__rig_name", "crew_grp__crew_grp_name", "fs_emp__rank__rank_order", "fs_emp__fs_emp_lname")[offset : offset + PAGE_SIZE]
        return Response({"count": total, "page_size": PAGE_SIZE, "results": [_row(r) for r in page]})

    @action(detail=False, methods=["get"])
    def options(self, request):
        """Rigs with their crew groups, for the pickers."""
        groups = {}
        for g in MstCrewGrp.objects.all().order_by("crew_grp_name"):
            groups.setdefault(g.rig_id, []).append({"id": g.crew_grp_id, "name": g.crew_grp_name})
        rigs = MstRig.objects.filter(pk__in=groups.keys()).order_by("rig_name")
        return Response({"today": timezone.now().date().isoformat(), "rigs": [{"id": r.rig_id, "name": r.rig_name, "groups": groups[r.rig_id]} for r in rigs]})

    @action(detail=False, methods=["get"])
    def candidates(self, request):
        """Active employees who are in no crew group at the moment, for the picker."""
        text = (request.query_params.get("q") or "").strip()
        emps = _scoped_emp(request, MstFsEmployee.objects.filter(fs_emp_active="Y").exclude(pk__in=CrewGrpDtl.objects.filter(crew_grp_to__isnull=True).values("fs_emp_id")))
        if text:
            cond = Q(fs_emp_fname__icontains=text) | Q(fs_emp_lname__icontains=text)
            if text.isdigit():
                cond |= Q(fs_emp_staff_id=int(text))
            emps = emps.filter(cond)
        emps = emps.select_related("rank").order_by("fs_emp_lname", "fs_emp_fname")[:100]
        return Response([{"id": e.pk, "name": _name(e), "staff_id": e.fs_emp_staff_id, "rank_name": e.rank.rank_name} for e in emps])

    @action(detail=False, methods=["post"])
    def resolve(self, request):
        """Staff codes pasted from Excel: who they are, split into people in no group (can be added), people in another group (can be moved) and codes not found."""
        import re

        codes = list(dict.fromkeys(int(c) for c in re.findall(r"\d{4,}", str(request.data.get("text") or ""))))[:MAX_PEOPLE]
        emps = {e.fs_emp_staff_id: e for e in _scoped_emp(request, MstFsEmployee.objects.filter(fs_emp_staff_id__in=codes, fs_emp_active="Y")).select_related("rank")}
        open_rows = {r.fs_emp_id: r for r in CrewGrpDtl.objects.filter(crew_grp_to__isnull=True, fs_emp_id__in=[e.pk for e in emps.values()]).select_related("rig", "crew_grp")}
        free, elsewhere, unknown = [], [], []
        for c in codes:
            e = emps.get(c)
            if not e:
                unknown.append(c)
                continue
            item = {"id": e.pk, "name": _name(e), "staff_id": e.fs_emp_staff_id, "rank_name": e.rank.rank_name}
            cur = open_rows.get(e.pk)
            if cur:
                elsewhere.append({**item, "rig": cur.rig_id, "rig_name": cur.rig.rig_name, "crew_grp": cur.crew_grp_id, "crew_grp_name": cur.crew_grp.crew_grp_name})
            else:
                free.append(item)
        return Response({"free": free, "elsewhere": elsewhere, "unknown": unknown})

    def _people(self, request, ids, errors):
        try:
            ids = [int(i) for i in ids or []]
        except (TypeError, ValueError):
            ids = []
        if not ids:
            errors["employees"] = "Select at least one employee."
        elif len(ids) > MAX_PEOPLE:
            errors["employees"] = f"Select at most {MAX_PEOPLE} employees at a time."
        if errors:
            return []
        emps = {e.pk: e for e in _scoped_emp(request, MstFsEmployee.objects.filter(pk__in=ids)).select_related("rank")}
        missing = [i for i in ids if i not in emps]
        if missing:
            errors["employees"] = "One of the employees was not found or is not yours to change."
            return []
        return [emps[i] for i in dict.fromkeys(ids)]

    def create(self, request):
        errors = {}
        today = timezone.now().date()
        data = request.data
        try:
            group = MstCrewGrp.objects.select_related("rig").get(pk=data.get("crew_grp"))
        except (MstCrewGrp.DoesNotExist, ValueError, TypeError):
            group = None
            errors["crew_grp"] = "Select the crew group."
        start = _d(data.get("from"), "from", errors, "from date")
        if start and start > today:
            errors["from"] = "The from date cannot be in the future."
        people = self._people(request, data.get("employees"), errors)
        if errors:
            return Response(errors, status=400)
        problems = []
        for e in people:
            if e.fs_emp_active != "Y":
                problems.append(f"{_name(e)} is not an active employee.")
                continue
            open_row = CrewGrpDtl.objects.filter(fs_emp=e, crew_grp_to__isnull=True).select_related("crew_grp", "rig").first()
            if open_row:
                problems.append(f"{_name(e)} is already in {open_row.rig.rig_name} group {open_row.crew_grp.crew_grp_name}. Use Move instead.")
                continue
            clash = CrewGrpDtl.objects.filter(fs_emp=e, crew_grp_to__gte=start).select_related("crew_grp", "rig").first()
            if clash:
                problems.append(f"{_name(e)} was in {clash.rig.rig_name} group {clash.crew_grp.crew_grp_name} until {_fmt(clash.crew_grp_to)}, which is after {_fmt(start)}.")
        if problems:
            return Response({"employees": problems[:10], "_": "Nobody was added."}, status=400)
        uid, _n = _audit.current_user(request)
        now = timezone.now()
        made = []
        with transaction.atomic():
            for e in people:
                made.append(CrewGrpDtl.objects.create(fs_emp=e, rig=group.rig, crew_grp=group, crew_grp_from=start, cr_user_id=uid or 1, cr_dt=now))
        for r in made:
            _created(request, r)
        return Response({"added": len(made)}, status=201)

    @action(detail=False, methods=["post"])
    def close(self, request):
        """Close open rows: the employee leaves the group on the given date (inclusive)."""
        errors = {}
        today = timezone.now().date()
        end = _d(request.data.get("to"), "to", errors, "to date")
        if end and end > today:
            errors["to"] = "The to date cannot be in the future."
        if errors:
            return Response(errors, status=400)
        rows = list(self._rows(request).filter(pk__in=request.data.get("ids") or [], crew_grp_to__isnull=True))
        if not rows:
            return Response({"_": "Nothing to close."}, status=400)
        early = [r for r in rows if end < r.crew_grp_from]
        if early:
            return Response({"to": f"The to date is before the from date of {_name(early[0].fs_emp)} ({_fmt(early[0].crew_grp_from)})."}, status=400)
        uid, _n = _audit.current_user(request)
        now = timezone.now()
        with transaction.atomic():
            olds = {r.pk: _audit.snapshot(r) for r in rows}
            for r in rows:
                r.crew_grp_to, r.mod_user_id, r.mod_dt = end, uid, now
                r.save(update_fields=["crew_grp_to", "mod_user_id", "mod_dt"])
        for r in rows:
            _updated(request, r, olds[r.pk])
        return Response({"closed": len(rows)})

    @action(detail=False, methods=["post"])
    def move(self, request):
        """Put employees into another crew group from a date: the old row is closed the day before."""
        errors = {}
        today = timezone.now().date()
        try:
            group = MstCrewGrp.objects.select_related("rig").get(pk=request.data.get("crew_grp"))
        except (MstCrewGrp.DoesNotExist, ValueError, TypeError):
            group = None
            errors["crew_grp"] = "Select the crew group to move to."
        start = _d(request.data.get("from"), "from", errors, "from date")
        if start and start > today:
            errors["from"] = "The from date cannot be in the future."
        people = self._people(request, request.data.get("employees"), errors)
        if errors:
            return Response(errors, status=400)
        pairs, problems = [], []
        for e in people:
            old = CrewGrpDtl.objects.filter(fs_emp=e, crew_grp_to__isnull=True).select_related("crew_grp", "rig").first()
            if not old:
                problems.append(f"{_name(e)} is in no crew group. Use Add instead.")
            elif old.crew_grp_id == group.pk:
                problems.append(f"{_name(e)} is already in {group.rig.rig_name} group {group.crew_grp_name}.")
            elif old.crew_grp_from > start - timedelta(days=1):
                problems.append(f"{_name(e)} joined group {old.crew_grp.crew_grp_name} on {_fmt(old.crew_grp_from)}; choose a later date.")
            else:
                pairs.append((e, old))
        if problems:
            return Response({"employees": problems[:10], "_": "Nobody was moved."}, status=400)
        uid, _n = _audit.current_user(request)
        now = timezone.now()
        made = []
        with transaction.atomic():
            for e, old in pairs:
                before = _audit.snapshot(old)
                old.crew_grp_to, old.mod_user_id, old.mod_dt = start - timedelta(days=1), uid, now
                old.save(update_fields=["crew_grp_to", "mod_user_id", "mod_dt"])
                made.append((old, before, CrewGrpDtl.objects.create(fs_emp=e, rig=group.rig, crew_grp=group, crew_grp_from=start, cr_user_id=uid or 1, cr_dt=now)))
        for old, before, new in made:
            _updated(request, old, before)
            _created(request, new)
        return Response({"moved": len(made), "moves": [{"old": o.pk, "new": n.pk} for o, _b, n in made]})

    @action(detail=False, methods=["post"], url_path="undo-move")
    def undo_move(self, request):
        """Take back a move just made: the new row goes, the old row is open again. Refused when the new row has been changed since."""
        pairs = request.data.get("moves") or []
        if not isinstance(pairs, list) or not pairs or len(pairs) > MAX_PEOPLE:
            return Response({"_": "Nothing to undo."}, status=400)
        work, problems = [], []
        for m in pairs:
            try:
                new = self._rows(request).get(pk=int(m.get("new")))
                old = self._rows(request).get(pk=int(m.get("old")))
            except (CrewGrpDtl.DoesNotExist, ValueError, TypeError, AttributeError):
                problems.append("A moved row no longer exists.")
                continue
            if new.crew_grp_to is not None or old.fs_emp_id != new.fs_emp_id or old.crew_grp_to is None or old.crew_grp_to != new.crew_grp_from - timedelta(days=1):
                problems.append(f"{_name(new.fs_emp)} has been changed since the move, so it cannot be undone here.")
            else:
                work.append((old, new))
        if problems:
            return Response({"_": "Nothing was undone.", "employees": problems[:10]}, status=400)
        uid, _n = _audit.current_user(request)
        now = timezone.now()
        done = []
        with transaction.atomic():
            for old, new in work:
                pre = _audit.before_delete(new)
                label = f"{_name(new.fs_emp)} · {new.rig.rig_name} {new.crew_grp.crew_grp_name} from {_fmt(new.crew_grp_from)}"
                before = _audit.snapshot(old)
                new.delete()
                old.crew_grp_to, old.mod_user_id, old.mod_dt = None, uid, now
                old.save(update_fields=["crew_grp_to", "mod_user_id", "mod_dt"])
                done.append((old, before, label, pre))
        for old, before, label, pre in done:
            _audit.log_deleted(request, ENTITY_KEY, label, pre)
            _updated(request, old, before)
        return Response({"undone": len(done)})

    def _left(self, request):
        today = timezone.now().date()
        return self._rows(request).filter(crew_grp_to__isnull=True).filter(Q(fs_emp__fs_emp_active="N") | Q(fs_emp__fs_emp_dol__lt=today))

    @action(detail=False, methods=["get"])
    def cleanup(self, request):
        """Open memberships of people who are no longer employees: they still count as members of their group."""
        rows = list(self._left(request).order_by("rig__rig_name", "crew_grp__crew_grp_name", "fs_emp__fs_emp_lname"))
        return Response({"count": len(rows), "results": [{**_row(r), "left_on": r.fs_emp.fs_emp_dol.isoformat() if r.fs_emp.fs_emp_dol else None} for r in rows]})

    @action(detail=False, methods=["post"], url_path="cleanup-close")
    def cleanup_close(self, request):
        """Close those memberships on the leaving date (or on the from date when that is earlier than the group start; or today when there is no leaving date)."""
        today = timezone.now().date()
        ids = request.data.get("ids")
        rows = self._left(request).select_related("fs_emp")
        if ids:
            rows = rows.filter(pk__in=ids)
        rows = list(rows)
        if not rows:
            return Response({"_": "Nothing to close."}, status=400)
        uid, _n = _audit.current_user(request)
        now = timezone.now()
        olds = {r.pk: _audit.snapshot(r) for r in rows}
        with transaction.atomic():
            for r in rows:
                end = min(r.fs_emp.fs_emp_dol or today, today)
                r.crew_grp_to = max(end, r.crew_grp_from)
                r.mod_user_id, r.mod_dt = uid, now
                r.save(update_fields=["crew_grp_to", "mod_user_id", "mod_dt"])
        for r in rows:
            _updated(request, r, olds[r.pk])
        return Response({"closed": len(rows)})


def _scoped_emp(request, qs):
    allowed = allowed_category_ids(request)
    return qs if allowed is None else qs.filter(fs_category_id__in=allowed)
