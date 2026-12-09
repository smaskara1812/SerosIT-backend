"""Rig Personnel > Client Manpower Approval (legacy page frmManpower_Approval, procedure Prc_Manpower_Approval; "Manpower Approval Tracking").

For one project (contract) and one of its rigs: has the client been sent each person's documents, and has the client approved the person? One row per person in
hr_manpower_approval holds Document Submitted (Y/N), the date submitted, the client's approval date and a remark. The grid lists every row of the contract and rig
plus the rig's active employees who have no row yet; those show as "Not submitted" and get a row only when something is entered for them.
Rules (decided 8 Dec 2026, from the legacy procedure with its slips corrected):
  - Document Submitted is Y or N; Y needs the date submitted, N must have no dates (a blank, as Make Employee writes it, counts as N)
  - the date submitted is not in the future; the client approval date needs Y, is not before the date submitted and not in the future
  - the remark is at most 75 characters (the column; the legacy box allowed 100)
  - the rank is kept as at the first save (the client approved the person for that rank); nothing here deletes a row (legacy had no working delete)
Who sees what: a project is listed when one of its rigs is among the user's mapped rigs (nobody mapped = every rig); active projects only unless ?ended=1; a person sees
only the employees of the FS categories mapped to them. Status is worked out from the dates: Not submitted, Awaiting client (submitted, with the days waiting), Approved.
"""

from datetime import date, datetime
from io import BytesIO

from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from core import audit as _audit
from core.dashboard_access import get_accessible_rig_ids
from core.models import MstFsEmployee, ProjectContract, ProjectContractDtl
from core.permissions import HasMenuPermission, get_user_access
from core.training_group import allowed_category_ids
from hr.models import ManpowerApproval

ENTITY_KEY = "hr.manpower_approval"
REMARK_MAX = 75


def _fmt(d):
    return d.strftime("%d/%m/%Y") if d else ""


def _iso(d):
    return d.isoformat() if d else None


def _parse(value):
    if value in (None, ""):
        return None, False
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date(), False
    except ValueError:
        return None, True


def status_of(row, today):
    """(code, days_waiting) from a row's dates: 'N' not submitted, 'W' awaiting the client, 'A' approved."""
    if row is None or row.doc_submitted != "Y":
        return "N", None
    if row.client_approval_dt:
        return "A", None
    return "W", (today - row.doc_submitted_dt).days if row.doc_submitted_dt else None


def check_row(doc, doc_dt, approval_dt, remarks, today):
    """The messages for one person's entry ({field: message}); doc is 'Y' or 'N'."""
    errors = {}
    if doc not in ("Y", "N"):
        errors["doc_submitted"] = "Document Submitted must be Y or N."
        return errors
    if doc == "Y" and not doc_dt:
        errors["doc_submitted_dt"] = "Enter the date the documents were submitted."
    if doc == "N" and (doc_dt or approval_dt):
        errors["doc_submitted"] = "Documents not submitted: remove the dates, or change Document Submitted to Y."
    if doc_dt and doc_dt > today:
        errors["doc_submitted_dt"] = "The submission date cannot be in the future."
    if approval_dt:
        if doc != "Y":
            errors.setdefault("client_approval_dt", "A client approval date needs Document Submitted = Y.")
        elif doc_dt and approval_dt < doc_dt:
            errors["client_approval_dt"] = "The client approval date cannot be before the submission date."
        if approval_dt > today:
            errors["client_approval_dt"] = "The client approval date cannot be in the future."
    if remarks and len(remarks) > REMARK_MAX:
        errors["remarks"] = f"The remark can be at most {REMARK_MAX} characters."
    return errors


class ManpowerApprovalViewSet(viewsets.ViewSet):
    permission_classes = [HasMenuPermission]
    entity_key = ENTITY_KEY
    action_perm_overrides = {"save": "edit"}  # creating rows inside save also needs Add (checked there)

    # ── who and what is in scope ─────────────────────────────────────────────────────────────────────────────────────────────────────

    def _rig_scope(self, request):
        return get_accessible_rig_ids(request)  # None = every rig

    def _contract_rigs(self, request, contract_id, include_closed_rigs=True):
        """{rig_id: (rig, active)} for the contract, limited to the user's rigs."""
        mine = self._rig_scope(request)
        out = {}
        for d in ProjectContractDtl.objects.filter(contract_id=contract_id).select_related("rig"):
            if mine is not None and d.rig_id not in mine:
                continue
            active = d.rig_active_to is None
            if d.rig_id in out and out[d.rig_id][1]:
                continue
            out[d.rig_id] = (d.rig, active)
        return out

    def _label(self, c):
        loc = c.location.location_name if c.location_id else ""
        op = c.operator.operator_short_name if c.operator_id else ""
        end = f" - {_fmt(c.prj_end_dt)}" if c.prj_end_dt else ""
        return f"{c.prj_contract_no} ({_fmt(c.prj_start_dt)}{end}: {loc} / {op})"

    # ── list: setup, or one rig's grid ───────────────────────────────────────────────────────────────────────────────────────────────

    def list(self, request):
        """No ?contract=: the projects (with their rigs) to choose from. With ?contract= and ?rig=: the grid."""
        today = timezone.now().date()
        cid, rid = request.query_params.get("contract"), request.query_params.get("rig")
        if not cid:
            ended = request.query_params.get("ended") == "1"
            mine = self._rig_scope(request)
            qs = ProjectContract.objects.select_related("location", "operator").order_by("-prj_start_dt")
            if not ended:
                qs = qs.filter(prj_end_dt__isnull=True)
            if mine is not None:
                qs = qs.filter(lines__rig_id__in=mine).distinct()
            out = []
            for c in qs:
                rigs = self._contract_rigs(request, c.pk)
                if not rigs:
                    continue
                out.append({"id": c.pk, "label": self._label(c), "ended": c.prj_end_dt is not None,
                            "rigs": sorted(({"id": r.pk, "name": r.rig_name, "active": a} for r, a in rigs.values()), key=lambda x: (not x["active"], x["name"]))})
            return Response({"today": today.isoformat(), "contracts": out})
        data, err = self._grid(request, cid, rid, today)
        if err:
            return Response({"detail": err}, status=400)
        return Response(data)

    def _grid(self, request, cid, rid, today):
        try:
            cid, rid = int(cid), int(rid)
        except (TypeError, ValueError):
            return None, "Select the project and the rig."
        rigs = self._contract_rigs(request, cid)
        if rid not in rigs:
            return None, "That rig is not available for this project."
        rig = rigs[rid][0]
        allowed = allowed_category_ids(request)
        rows = {r.fs_emp_id: r for r in ManpowerApproval.objects.filter(prj_contract_id=cid, rig_id=rid).select_related("fs_emp", "rank")}
        emps = {}
        for e in MstFsEmployee.objects.filter(rig_id=rid, fs_emp_active="Y").select_related("rank"):
            emps[e.pk] = e
        for fid, r in rows.items():
            emps.setdefault(fid, r.fs_emp)
        out, counts = [], {"N": 0, "W": 0, "A": 0}
        for e in sorted(emps.values(), key=lambda x: (str(x).lower(), x.pk)):
            if allowed is not None and e.fs_category_id not in allowed:
                continue
            r = rows.get(e.pk)
            st, waiting = status_of(r, today)
            counts[st] += 1
            out.append({
                "fs_emp": e.pk, "staff_id": e.fs_emp_staff_id, "name": str(e), "rank": (r.rank if r else e.rank).rank_name, "doj": _iso(e.fs_emp_doj),
                "active": e.fs_emp_active == "Y", "row": r.pk if r else None, "doc_submitted": "Y" if r and r.doc_submitted == "Y" else "N",
                "doc_submitted_dt": _iso(r.doc_submitted_dt) if r else None, "client_approval_dt": _iso(r.client_approval_dt) if r else None,
                "remarks": (r.remarks or "") if r else "", "status": st, "days_waiting": waiting,
            })
        return {"today": today.isoformat(), "rig": {"id": rig.pk, "name": rig.rig_name}, "counts": counts, "people": out, "remark_max": REMARK_MAX}, None

    # ── save ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

    @action(detail=False, methods=["post"])
    def save(self, request):
        """Body: {contract, rig, rows: [{fs_emp, doc_submitted, doc_submitted_dt, client_approval_dt, remarks}]} - the rows the user changed. All or nothing."""
        today = timezone.now().date()
        d = request.data
        try:
            cid, rid = int(d.get("contract")), int(d.get("rig"))
        except (TypeError, ValueError):
            return Response({"detail": "Select the project and the rig."}, status=400)
        rigs = self._contract_rigs(request, cid)
        if rid not in rigs:
            return Response({"detail": "That rig is not available for this project."}, status=400)
        rows_in = d.get("rows")
        if not isinstance(rows_in, list) or not rows_in:
            return Response({"detail": "There is nothing to save."}, status=400)
        access = get_user_access(request)
        can_add = access["is_admin"] or access["perms"].get(ENTITY_KEY, {}).get("add")
        allowed = allowed_category_ids(request)
        existing = {r.fs_emp_id: r for r in ManpowerApproval.objects.filter(prj_contract_id=cid, rig_id=rid).select_related("fs_emp", "rank")}
        emps = {e.pk: e for e in MstFsEmployee.objects.filter(pk__in=[x.get("fs_emp") for x in rows_in if str(x.get("fs_emp")).isdigit()]).select_related("rank")}
        errors, work = {}, []
        for x in rows_in:
            fid = int(x["fs_emp"]) if str(x.get("fs_emp")).isdigit() else None
            e = emps.get(fid)
            if e is None or (allowed is not None and e.fs_category_id not in allowed):
                errors[str(fid)] = {"_": "Person not found."}
                continue
            doc = (x.get("doc_submitted") or "N").strip().upper()
            doc_dt, bad1 = _parse(x.get("doc_submitted_dt"))
            ap_dt, bad2 = _parse(x.get("client_approval_dt"))
            remarks = (x.get("remarks") or "").strip()
            errs = check_row(doc, doc_dt, ap_dt, remarks, today)
            if bad1:
                errs["doc_submitted_dt"] = "Enter a valid date."
            if bad2:
                errs["client_approval_dt"] = "Enter a valid date."
            row = existing.get(fid)
            if row is None:
                if not (doc == "Y" or doc_dt or ap_dt or remarks):
                    continue  # nothing entered for a person with no row: no row is made
                if not can_add:
                    errs["_"] = "You do not have the right to add new rows."
                if e.rig_id != rid or e.fs_emp_active != "Y":
                    errs["_"] = f"{e} is not an active employee of this rig."
            if errs:
                errors[str(fid)] = {"name": str(e), **errs}
                continue
            work.append((e, row, doc, doc_dt, ap_dt, remarks))
        if errors:
            return Response({"detail": "Some rows need correcting.", "rows": errors}, status=400)
        if not work:
            return Response({"created": 0, "updated": 0})
        uid, _n = _audit.current_user(request)
        now = timezone.now()
        made, changed = [], []
        with transaction.atomic():
            for e, row, doc, doc_dt, ap_dt, remarks in work:
                if row is None:
                    row = ManpowerApproval.objects.create(
                        prj_contract_id=cid, rig_id=rid, fs_emp=e, rank_id=e.rank_id, doc_submitted=doc, doc_submitted_dt=doc_dt,
                        client_approval_dt=ap_dt, remarks=remarks or None, cr_user_id=uid or 1, cr_dt=now.date(),
                    )
                    made.append(row)
                    continue
                old = _audit.snapshot(row)
                new_vals = {"doc_submitted": doc, "doc_submitted_dt": doc_dt, "client_approval_dt": ap_dt, "remarks": remarks or None}
                if all(getattr(row, k) == v or (k == "doc_submitted" and (row.doc_submitted or "N") == v) for k, v in new_vals.items()):
                    continue
                for k, v in new_vals.items():
                    setattr(row, k, v)
                row.mod_user_id, row.mod_dt = uid or 1, now.date()
                row.save()
                changed.append((row, old))
        contract = ProjectContract.objects.get(pk=cid)
        for r in made:
            _audit.record_action(request, "create", ENTITY_KEY, r.pk, f"{r.fs_emp} · {rigs[rid][0].rig_name} · {contract.prj_contract_no}",
                                 {k: {"old": None, "new": v} for k, v in _audit.snapshot(r).items() if v not in (None, "")}, target=r)
        for r, old in changed:
            new = _audit.snapshot(r)
            diff = {k: {"old": old[k], "new": new[k]} for k in new if old.get(k) != new[k]}
            _audit.record_action(request, "update", ENTITY_KEY, r.pk, f"{r.fs_emp} · {rigs[rid][0].rig_name} · {contract.prj_contract_no}", diff or None, target=r)
        return Response({"created": len(made), "updated": len(changed)})

    # ── Excel ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

    @action(detail=False, methods=["get"])
    def export(self, request):
        today = timezone.now().date()
        data, err = self._grid(request, request.query_params.get("contract"), request.query_params.get("rig"), today)
        if err:
            return Response({"detail": err}, status=400)
        contract = ProjectContract.objects.select_related("location", "operator").get(pk=request.query_params["contract"])
        wb = Workbook()
        ws = wb.active
        ws.title = "Manpower Approval"
        thin = Side(style="thin", color="B0B0B0")
        box = Border(left=thin, right=thin, top=thin, bottom=thin)
        head = PatternFill(start_color="DCE6F5", end_color="DCE6F5", fill_type="solid")
        ws.cell(row=1, column=1, value="Client Manpower Approval").font = Font(bold=True, size=14)
        ws.cell(row=2, column=1, value=f"Project: {self._label(contract)}").font = Font(bold=True)
        ws.cell(row=3, column=1, value=f"Rig: {data['rig']['name']}    Report date: {_fmt(today)}").font = Font(bold=True)
        cols = ["Staff Code", "Employee", "Designation", "Date of Joining", "Status", "Days waiting", "Document Submitted", "Date Submitted", "Client Approval Date", "Remark"]
        for i, h in enumerate(cols, 1):
            c = ws.cell(row=5, column=i, value=h)
            c.font, c.fill, c.border, c.alignment = Font(bold=True), head, box, Alignment(horizontal="center", vertical="center", wrap_text=True)
        names = {"N": "Not submitted", "W": "Awaiting client", "A": "Approved"}
        for r, p in enumerate(data["people"], 6):
            vals = [p["staff_id"], p["name"], p["rank"], _fmt(date.fromisoformat(p["doj"])), names[p["status"]], p["days_waiting"], p["doc_submitted"],
                    _fmt(date.fromisoformat(p["doc_submitted_dt"])) if p["doc_submitted_dt"] else "",
                    _fmt(date.fromisoformat(p["client_approval_dt"])) if p["client_approval_dt"] else "", p["remarks"]]
            for i, v in enumerate(vals, 1):
                c = ws.cell(row=r, column=i, value=v)
                c.border = box
        for i, w in enumerate([12, 32, 26, 14, 16, 12, 12, 14, 16, 40], 1):
            ws.column_dimensions[chr(64 + i)].width = w
        buf = BytesIO()
        wb.save(buf)
        _audit.record_action(request, "export", ENTITY_KEY, 0, f"Manpower approval: {contract.prj_contract_no} / {data['rig']['name']}"[:200], None)
        resp = HttpResponse(buf.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="manpower-approval-{data["rig"]["name"].replace(" ", "-")}.xlsx"'
        return resp
