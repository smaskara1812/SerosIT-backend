"""Planned downtime: closing the system to everyone but App Admins for a stretch of time, telling people before, during and after.

Stages (Admin > Planned Downtime, core/downtime_views.py):
  draft      saved only; nobody is told, nothing changes.
  planned    checked and locked in (start in the future, end after start, no overlap). The scheduler sends the advance notices (notice_hours before the start,
             24 and 1 by default) and, when auto_start is on, starts it at the start time. The Home banner shows a countdown to everyone.
  active     the gate is closed: every request from a person who is not an App Admin is answered 503 with the message (core/jwt_auth.py, core/views.py sign-in,
             core/downtime_middleware.py for the public pages). Sessions are not ended: people carry on when it lifts. With pause_mail the scheduler sends no automatic
             mail meanwhile (it goes at the first run after). Ends by hand, or at the expected end when auto_end is on; "extend" moves the end.
  ended      the gate is open again; actual start and end are kept.
  cancelled  from draft, planned or active; a "cancelled" mail goes only when a notice was already sent.
Every change is written to the downtime's own log and to the audit history. The gate reads one cached answer (a few seconds old at most: the web server and the
scheduler are separate processes), and manage.py end_downtime opens it from the server when nobody can sign in."""

import datetime
import json
import logging
import threading
from html import escape

from django.core.cache import cache
from django.db.models import Q

from .models import Downtime, MstUser, UserProfile

log = logging.getLogger("seros.scheduler")

CACHE_KEY = "downtime_active"
CACHE_SECONDS = 5
OPEN_STATES = ("planned", "active")
TRIGGER_CODE = "auto.downtime"
MESSAGE_MAX = 600
# calls that must always work while it is active, so a signed-in person can see why and a session can carry on or end
EXEMPT_PATHS = ("/api/downtime/status/", "/api/auth/token/refresh/", "/api/auth/logout/", "/api/auth/me/")


class DowntimeError(Exception):
    """A refused change, worded for the person."""


def _now():
    return datetime.datetime.now().replace(microsecond=0)


def fmt(dt):
    return dt.strftime("%d %b %Y, %H:%M") if dt else ""


# ── the gate ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def clear_cache():
    cache.delete(CACHE_KEY)


def settle(now=None):
    """Starts a planned downtime whose start time has come (when it starts by itself) and ends a running one whose expected end has come (when it ends by itself),
    at once, without waiting for the scheduler, which only runs every 30 minutes. Safe from any process: a row is claimed with one conditional update, so two
    workers cannot both start it. The mail goes out in the background."""
    now = now or _now()
    if not Downtime.objects.filter(status="active").exists():
        for d in Downtime.objects.filter(status="planned", auto_start=True, start_at__lte=now, end_at__gt=now).order_by("start_at")[:1]:
            if Downtime.objects.filter(pk=d.pk, status="planned").update(status="active", actual_start=now) == 1:
                d.refresh_from_db()
                note(d, "system", "Started automatically at the start time")
                d.save(update_fields=["log"])
                send_in_background(d, "started")
    for d in Downtime.objects.filter(status="active", auto_end=True, end_at__lte=now):
        if Downtime.objects.filter(pk=d.pk, status="active").update(status="ended", actual_end=now) == 1:
            d.refresh_from_db()
            note(d, "system", "Ended automatically at the expected end")
            d.save(update_fields=["log"])
            send_in_background(d, "ended")


def active():
    """The active downtime as a small dict, or None. Cached for a few seconds."""
    got = cache.get(CACHE_KEY)
    if got is None:
        try:
            settle()
            d = Downtime.objects.filter(status="active").order_by("-downtime_id").first()
        except Exception:  # the table is not there yet (migration not run): never block anyone
            return None
        got = {"none": True} if d is None else {"id": d.downtime_id, "title": d.title, "message": d.message, "start_at": d.start_at.isoformat(), "end_at": d.end_at.isoformat(), "pause_mail": d.pause_mail}
        cache.set(CACHE_KEY, got, CACHE_SECONDS)
    return None if got.get("none") else got


def login_is_admin(login_id):
    """True for a Django superuser or an App Admin profile with this login."""
    from django.contrib.auth import get_user_model

    login_id = (login_id or "").strip()
    if not login_id:
        return False
    if get_user_model().objects.filter(username=login_id, is_superuser=True).exists():
        return True
    return UserProfile.objects.filter(user_login_id=login_id, is_app_admin=True).exists()


def refusal(d=None):
    d = d or active()
    return {"detail": d["message"] or "The system is down for maintenance.", "code": "downtime", "title": d["title"], "end_at": d["end_at"], "start_at": d["start_at"]}


def blocks(user, path):
    """The active downtime if this signed-in person is shut out of this path, else None."""
    d = active()
    if d is None or path in EXEMPT_PATHS:
        return None
    if user is not None and (getattr(user, "is_superuser", False) or login_is_admin(getattr(user, "username", ""))):
        return None
    return d


def mail_paused():
    d = active()
    return bool(d and d["pause_mail"])


# ── what the page and the banner read ───────────────────────────────────────────────────────────────────────────────────────

def as_dict(d):
    try:
        log_rows = json.loads(d.log or "[]")
    except ValueError:
        log_rows = []
    return {
        "id": d.downtime_id, "title": d.title, "reason": d.reason, "message": d.message, "status": d.status,
        "start_at": d.start_at.isoformat(), "end_at": d.end_at.isoformat(),
        "auto_start": d.auto_start, "auto_end": d.auto_end, "notice_hours": d.notice_hours, "notices_sent": d.notices_sent,
        "audience_all": d.audience_all, "audience_emails": d.audience_emails, "pause_mail": d.pause_mail,
        "actual_start": d.actual_start.isoformat() if d.actual_start else None, "actual_end": d.actual_end.isoformat() if d.actual_end else None,
        "created_by": d.created_by, "created_at": d.created_at.isoformat(), "log": log_rows,
        "recipient_count": len(recipients(d)),
    }


def public_status():
    """What anyone (signed in or not) may be told: the downtime now on, or the next one planned, with its message. Nothing else."""
    a = active()
    if a:
        return {"state": "active", "title": a["title"], "message": a["message"], "start_at": a["start_at"], "end_at": a["end_at"]}
    n = Downtime.objects.filter(status="planned", start_at__gt=_now() - datetime.timedelta(minutes=1)).order_by("start_at").first()
    if n and n.start_at - _now() <= datetime.timedelta(days=7):
        return {"state": "planned", "title": n.title, "message": n.message, "start_at": n.start_at.isoformat(), "end_at": n.end_at.isoformat()}
    return {"state": "none"}


# ── recipients and mail ──────────────────────────────────────────────────────────────────────────────────────────────────────

def parse_hours(text):
    out = []
    for p in (text or "").replace(";", ",").split(","):
        p = p.strip()
        if not p:
            continue
        try:
            h = float(p)
        except ValueError:
            raise DowntimeError(f"'{p}' is not a number of hours for the advance notices.") from None
        if h <= 0 or h > 24 * 14:
            raise DowntimeError("An advance notice must be between a little over 0 and 336 hours (14 days) before the start.")
        out.append(int(h) if h == int(h) else h)
    return sorted(set(out), reverse=True)


def recipients(d):
    if d.audience_all:
        # the same people who can sign in (core/auth_backend.py): marked active and no leaving date in the past
        qs = MstUser.objects.filter(user_active="Y").filter(Q(user_to__isnull=True) | Q(user_to__gte=datetime.date.today())).exclude(user_email__isnull=True).exclude(user_email="")
        return sorted({u.user_email.strip() for u in qs if "@" in (u.user_email or "")})
    return sorted({a.strip() for a in (d.audience_emails or "").replace("\n", ",").replace(";", ",").split(",") if "@" in a})


_KINDS = {
    "notice": ("Planned downtime", "The system will be closed for maintenance."),
    "started": ("Downtime has started", "The system is now closed for maintenance."),
    "extended": ("Downtime extended", "The maintenance is taking longer than planned. The new expected end is below."),
    "ended": ("System is back", "The maintenance is finished. You can use the system again."),
    "cancelled": ("Downtime cancelled", "The planned maintenance has been cancelled. The system stays available."),
}


_LOOK = {  # the chip colour and the one line to act on, per mail
    "notice": ("#b45309", "#fef3c7", "Please save your work and sign out before the system closes."),
    "started": ("#b91c1c", "#fee2e2", "The system is closed. Please do not try to sign in until it is back."),
    "extended": ("#b45309", "#fef3c7", "Thank you for your patience. The new expected time is below."),
    "ended": ("#047857", "#d1fae5", "You can sign in and carry on where you left off."),
    "cancelled": ("#475569", "#e2e8f0", "No action is needed. The system stays available."),
}


def build_mail(d, kind):
    """-> (subject, html, text). The HTML is the Seros mail layout (hr/mail_theme.py): navy header with the logo, the teal-to-navy stripe, a card with the times."""
    from html import escape as esc

    from hr import mail_theme as t

    head, line = _KINDS[kind]
    subject = f"{head}: {d.title} ({fmt(d.start_at)})" if kind in ("notice", "cancelled") else f"{head}: {d.title}"
    rows = [("System closes", fmt(d.start_at)), ("Expected back", fmt(d.end_at))]
    if kind == "ended" and d.actual_end:
        rows = [("Closed at", fmt(d.actual_start)), ("Back at", fmt(d.actual_end))]
    if kind == "started":
        rows = [("Closed at", fmt(d.actual_start or d.start_at)), ("Expected back", fmt(d.end_at))]
    ink, tint, act = _LOOK[kind]
    cells = "".join(
        f'<td width="{100 // len(rows)}%" valign="top" style="padding:16px 18px;">'
        f'<div style="font-size:11px;font-weight:700;letter-spacing:1.5px;text-transform:uppercase;color:{t.GRAPHITE_400};">{esc(k)}</div>'
        f'<div style="font-size:17px;font-weight:700;color:{t.NAVY_800};padding-top:4px;">{esc(v)}</div></td>'
        for k, v in rows
    )
    facts = (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:18px 0 6px 0;background:{t.NAVY_50};border:1px solid {t.NAVY_100};border-radius:12px;"><tr>{cells}</tr></table>'
    )
    msg = (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin:18px 0 0 0;"><tr>'
        f'<td style="border-left:4px solid {t.TEAL};padding:6px 0 6px 16px;font-size:15px;line-height:24px;color:{t.GRAPHITE_700};">{esc(d.message).replace(chr(10), "<br>")}</td></tr></table>'
        if d.message.strip() else ""
    )
    body = (
        f'<p style="margin:0 0 4px 0;font-size:16px;line-height:25px;color:{t.GRAPHITE_700};">{esc(line)}</p>'
        f"{facts}{msg}"
        f'<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="margin:22px 0 0 0;"><tr>'
        f'<td bgcolor="{tint}" style="background:{tint};border-radius:10px;padding:12px 18px;font-size:14px;font-weight:600;color:{ink};">{esc(act)}</td></tr></table>'
    )
    html = t.render(d.title, body, preheader=f"{head}: {fmt(d.start_at)} to {fmt(d.end_at)}", eyebrow=head, footer="You received it because it affects your use of Seros-IS.")
    text = f"{head}: {d.title}\n{line}\n" + "\n".join(f"{k}: {v}" for k, v in rows) + (f"\n\n{d.message}" if d.message.strip() else "") + f"\n\n{act}\n\nSeros-IS automatic notice."
    return subject, html, text


def t_logo():
    from hr import mail_theme

    return mail_theme.logo_image()


def send_mail(d, kind):
    """Sends one of the downtime mails to its audience (Bcc, so people do not see each other). Never raises. Returns the number of recipients."""
    from . import mailer

    to = recipients(d)
    if not to:
        return 0
    try:
        subject, html, text = build_mail(d, kind)
        res = mailer.send_scheduled_email(subject, html, text, bcc=to, from_name="Seros-IS", inline_images=t_logo(), trigger=subject[:200], trigger_code=TRIGGER_CODE, designated=False)
        if not res.get("ok"):
            log.warning("downtime mail '%s' failed: %s", kind, res.get("error"))
    except Exception:
        log.exception("downtime mail '%s' could not be sent", kind)
    return len(to)


def send_in_background(d, kind):
    def run():
        from django.db import close_old_connections

        try:
            send_mail(Downtime.objects.get(pk=d.downtime_id), kind)
        finally:
            close_old_connections()

    threading.Thread(target=run, daemon=True).start()


# ── changes ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def note(d, by, what):
    try:
        rows = json.loads(d.log or "[]")
    except ValueError:
        rows = []
    rows.append({"at": _now().isoformat(), "by": by, "what": what})
    d.log = json.dumps(rows[-100:])


def _check_fields(data, d=None):
    out = {}
    title = (data.get("title", d.title if d else "") or "").strip()
    if not title:
        raise DowntimeError("Give the downtime a title.")
    if len(title) > 120:
        raise DowntimeError("The title can be at most 120 characters.")
    out["title"] = title
    for k in ("reason", "message"):
        v = (data.get(k, getattr(d, k) if d else "") or "").strip()
        if k == "message" and len(v) > MESSAGE_MAX:
            raise DowntimeError(f"The message can be at most {MESSAGE_MAX} characters.")
        out[k] = v
    for k in ("start_at", "end_at"):
        v = data.get(k, getattr(d, k).isoformat() if d else None)
        try:
            out[k] = v if isinstance(v, datetime.datetime) else datetime.datetime.fromisoformat(str(v)[:19])
        except (TypeError, ValueError):
            raise DowntimeError("Give a start and an expected end date and time.") from None
    if out["end_at"] <= out["start_at"]:
        raise DowntimeError("The expected end must be after the start.")
    for k, default in (("auto_start", True), ("auto_end", False), ("audience_all", True), ("pause_mail", True)):
        out[k] = bool(data.get(k, getattr(d, k) if d else default))
    hours = data.get("notice_hours", d.notice_hours if d else "24,1")
    out["notice_hours"] = ",".join(str(h) for h in parse_hours(hours if isinstance(hours, str) else ",".join(str(x) for x in hours)))
    emails = data.get("audience_emails", d.audience_emails if d else "")
    if not out["audience_all"]:
        found = [a.strip() for a in (emails or "").replace("\n", ",").replace(";", ",").split(",") if a.strip()]
        bad = [a for a in found if "@" not in a or " " in a]
        if bad:
            raise DowntimeError(f"'{bad[0]}' is not a valid e-mail address.")
        if not found:
            raise DowntimeError("Add at least one address, or choose everyone.")
        emails = ", ".join(dict.fromkeys(found))
    out["audience_emails"] = emails or ""
    return out


def create(data, by):
    f = _check_fields(data)
    d = Downtime(**f, status="draft", created_by=by)
    note(d, by, "Created as a draft")
    d.save()
    return d


def edit(d, data, by):
    if d.status not in ("draft", "planned"):
        raise DowntimeError("Only a draft or a planned downtime can be edited. Use Extend to move the end of one that is running.")
    f = _check_fields(data, d)
    if d.status == "planned":
        _no_overlap(d, f["start_at"], f["end_at"])
        if f["start_at"] <= _now():
            raise DowntimeError("The start must still be in the future.")
        if f["start_at"] != d.start_at or f["notice_hours"] != d.notice_hours:
            f["notices_sent"] = _past_notices(f["start_at"], f["notice_hours"])
    for k, v in f.items():
        setattr(d, k, v)
    note(d, by, "Edited")
    d.save()
    return d


def _no_overlap(d, start, end):
    for o in Downtime.objects.filter(status__in=OPEN_STATES).exclude(pk=d.pk):
        if o.start_at < end and start < o.end_at:
            raise DowntimeError(f"It overlaps '{o.title}' ({fmt(o.start_at)} to {fmt(o.end_at)}).")


def _past_notices(start, hours_text):
    """Notices whose moment has already passed are marked dealt with, so planning late does not send a stale "24 hours" notice."""
    now = _now()
    return ",".join(str(h) for h in parse_hours(hours_text) if start - datetime.timedelta(hours=h) <= now)


def plan(d, by):
    if d.status != "draft":
        raise DowntimeError("Only a draft can be planned.")
    if d.start_at <= _now():
        raise DowntimeError("The start must be in the future. To close the system now, use Start now.")
    _no_overlap(d, d.start_at, d.end_at)
    d.notices_sent = _past_notices(d.start_at, d.notice_hours)
    d.status = "planned"
    note(d, by, "Planned")
    d.save()
    clear_cache()
    return d


def start(d, by, now=None, automatic=False):
    if d.status not in ("draft", "planned"):
        raise DowntimeError("Only a draft or a planned downtime can be started.")
    if Downtime.objects.filter(status="active").exclude(pk=d.pk).exists():
        raise DowntimeError("Another downtime is active. End it first.")
    now = now or _now()
    d.status, d.actual_start = "active", now
    if d.end_at <= now:
        d.end_at = now + datetime.timedelta(hours=1)
    note(d, by, "Started automatically at the start time" if automatic else "Started")
    d.save()
    clear_cache()
    return d


def end(d, by, automatic=False):
    if d.status != "active":
        raise DowntimeError("Only a downtime that is running can be ended.")
    d.status, d.actual_end = "ended", _now()
    note(d, by, "Ended automatically at the expected end" if automatic else "Ended")
    d.save()
    clear_cache()
    return d


def extend(d, by, new_end):
    if d.status != "active":
        raise DowntimeError("Only a downtime that is running can be extended.")
    try:
        new_end = new_end if isinstance(new_end, datetime.datetime) else datetime.datetime.fromisoformat(str(new_end)[:19])
    except (TypeError, ValueError):
        raise DowntimeError("Give the new expected end date and time.") from None
    if new_end <= _now():
        raise DowntimeError("The new end must be in the future.")
    if new_end <= d.end_at:
        raise DowntimeError("The new end must be later than the current expected end.")
    old = d.end_at
    d.end_at = new_end
    note(d, by, f"Extended from {fmt(old)} to {fmt(new_end)}")
    d.save()
    clear_cache()
    return d


def cancel(d, by):
    if d.status not in ("draft", "planned", "active"):
        raise DowntimeError("This downtime is already finished.")
    was_active = d.status == "active"
    d.status = "cancelled"
    if was_active:
        d.actual_end = _now()
    note(d, by, "Cancelled")
    d.save()
    clear_cache()
    return d


def notice_was_sent(d):
    return bool(d.notices_sent) and any(h for h in d.notices_sent.split(",") if h)


# ── the scheduler's part ─────────────────────────────────────────────────────────────────────────────────────────────────────

def tick(now=None):
    """Called by every scheduler run (core/scheduler.py): sends the advance notices that are due, starts a planned downtime at its start time and ends a running
    one at its expected end when those are set to happen by themselves. Safe to repeat. Returns what it did."""
    now = now or _now()
    done = {"notices": 0, "started": 0, "ended": 0}
    for d in Downtime.objects.filter(status="planned"):
        sent = [x for x in d.notices_sent.split(",") if x]
        if d.start_at > now:
            for h in parse_hours(d.notice_hours):
                if str(h) not in sent and now >= d.start_at - datetime.timedelta(hours=h):
                    sent.append(str(h))
                    d.notices_sent = ",".join(sent)
                    note(d, "scheduler", f"Notice sent ({h} h before)")
                    d.save(update_fields=["notices_sent", "log"])
                    send_mail(d, "notice")
                    done["notices"] += 1
                    break  # one notice per run: a run that was late does not send two at once
        elif d.auto_start:
            start(d, "scheduler", now, automatic=True)
            send_mail(d, "started")
            done["started"] += 1
    for d in Downtime.objects.filter(status="active", auto_end=True, end_at__lte=now):
        end(d, "scheduler", automatic=True)
        send_mail(d, "ended")
        done["ended"] += 1
    return done
