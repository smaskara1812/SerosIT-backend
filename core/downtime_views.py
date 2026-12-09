"""Admin > Planned Downtime (App Admin only, no rights can be given for it) and the public status the banner and the maintenance screen read.

GET  admin/downtime/              every downtime, newest first, with the one running now
POST admin/downtime/              create a draft
GET/PUT/DELETE admin/downtime/<id>/   one; edit (draft or planned); delete (draft, cancelled or ended)
POST admin/downtime/<id>/<action>/    plan | start {confirm: "START DOWNTIME"} | end | extend {end_at} | cancel | notify (send an advance notice now)
GET  downtime/status/             no sign-in: {state: none|planned|active, title, message, start_at, end_at}; nothing else"""

from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import audit as _audit
from . import downtime
from .models import Downtime
from .notice_board import poster_name
from .permissions import IsAppAdmin

START_PHRASE = "START DOWNTIME"
ACTIONS = ("plan", "start", "end", "extend", "cancel", "notify")


def _payload():
    rows = [downtime.as_dict(d) for d in Downtime.objects.order_by("-start_at")[:60]]
    return {"items": rows, "start_phrase": START_PHRASE, "now": downtime._now().isoformat(), "active": downtime.active() is not None}


def _audit_it(request, action, d, changes=None):
    _audit.record_action(request, action, "downtime", d.downtime_id, d.title, changes or {"status": {"old": "", "new": d.status}})


@api_view(["GET", "POST"])
@permission_classes([IsAppAdmin])
def downtime_list(request):
    if request.method == "GET":
        return Response(_payload())
    try:
        d = downtime.create(request.data or {}, poster_name(request.user))
    except downtime.DowntimeError as e:
        return Response({"detail": str(e)}, status=400)
    _audit_it(request, "create", d)
    return Response({**_payload(), "id": d.downtime_id}, status=201)


@api_view(["GET", "PUT", "DELETE"])
@permission_classes([IsAppAdmin])
def downtime_one(request, pk):
    d = Downtime.objects.filter(pk=pk).first()
    if d is None:
        return Response({"detail": "This downtime no longer exists."}, status=404)
    if request.method == "GET":
        return Response(downtime.as_dict(d))
    try:
        if request.method == "DELETE":
            if d.status not in ("draft", "cancelled", "ended"):
                raise downtime.DowntimeError("A planned or running downtime must be cancelled before it can be deleted.")
            _audit_it(request, "delete", d)
            d.delete()
            return Response(_payload())
        before = downtime.as_dict(d)
        downtime.edit(d, request.data or {}, poster_name(request.user))
    except downtime.DowntimeError as e:
        return Response({"detail": str(e)}, status=400)
    after = downtime.as_dict(d)
    ch = {k: {"old": before[k], "new": after[k]} for k in ("title", "reason", "message", "start_at", "end_at", "auto_start", "auto_end", "notice_hours", "audience_all", "audience_emails", "pause_mail") if before[k] != after[k]}
    _audit_it(request, "update", d, ch or None)
    return Response({**_payload(), "id": d.downtime_id})


@api_view(["POST"])
@permission_classes([IsAppAdmin])
def downtime_action(request, pk, action):
    d = Downtime.objects.filter(pk=pk).first()
    if d is None:
        return Response({"detail": "This downtime no longer exists."}, status=404)
    if action not in ACTIONS:
        return Response({"detail": "Unknown action."}, status=404)
    by = poster_name(request.user)
    body = request.data or {}
    old = d.status
    try:
        if action == "plan":
            downtime.plan(d, by)
        elif action == "start":
            if (body.get("confirm") or "").strip() != START_PHRASE:
                raise downtime.DowntimeError(f"Type {START_PHRASE} exactly to confirm. Everyone except App Admins will be shut out at once.")
            downtime.start(d, by)
            downtime.send_in_background(d, "started")
        elif action == "end":
            downtime.end(d, by)
            downtime.send_in_background(d, "ended")
        elif action == "extend":
            downtime.extend(d, by, body.get("end_at"))
            downtime.send_in_background(d, "extended")
        elif action == "cancel":
            sent = downtime.notice_was_sent(d) or d.status == "active"
            downtime.cancel(d, by)
            if sent:
                downtime.send_in_background(d, "cancelled")
        elif action == "notify":
            if d.status not in ("planned", "active"):
                raise downtime.DowntimeError("Only a planned downtime can be announced.")
            downtime.note(d, by, "Notice sent by hand")
            d.save(update_fields=["log"])
            downtime.send_in_background(d, "notice")
    except downtime.DowntimeError as e:
        return Response({"detail": str(e)}, status=400)
    _audit_it(request, action if action != "plan" else "update", d, {"status": {"old": old, "new": d.status}, "action": {"old": "", "new": action}})
    return Response({**_payload(), "id": d.downtime_id})


@api_view(["GET"])
@permission_classes([AllowAny])
def downtime_status(request):
    return Response(downtime.public_status())
