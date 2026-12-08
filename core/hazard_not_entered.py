"""The "Hazard Card Not Entered" mail (a NEW alert, no legacy counterpart): one mail per active rig that has had no hazard card ENTERED in the system for the
alert's Window days (7), sent every day at the alert's Start Time (17:00).

Which rigs: working drilling rigs: sub-type 2 and 3 (as Drilling Info Status), latest project line open (no rig end date, no project end date, as alert 231) and a daily drilling report entered in the last Window days (the Rig Utilisation dashboard's idea of an active rig).
When was the last entry: the date the newest hazard card of the rig was ENTERED (hazard_card.cr_dt, not the date of the event), cards marked deleted not counted. A rig
that started its project line less than Window days ago is given that long from its start (so a new rig is not flagged on day one); a rig that never entered a
card is flagged once Window days have passed since its project line started.

How often one rig is mailed: the first day the gap reaches Window days, then again every REPEAT_DAYS (3) days while it lasts, not every day. This is worked out from
the Email Log (the last successful mail of that rig), so nothing extra is stored: a card entered in between ends the gap, and a later gap mails at once again. A
run that is repeated the same day (the scheduler's hourly retries, or Send now) does not mail a rig twice. REPEAT_DAYS is the one number to change if the gap between
reminders should be different.

Who gets a rig's mail: the same rule as alert 231 (core/drilling_info_not_entered.recipients_for_rig): the rig's rows in Masters > Rig Alert Recipients (To, Cc or
Bcc, active today: this is where the rig's own group, for example its HSE person, is set up) plus the alert's own recipients (Alert To Users: Amit Katiyar as To,
and any Bcc). An address is listed once, the strongest type winning. A rig with no To address is reported as a failure after the other rigs' mails have gone."""

import datetime
import html as _html

from django.db.models import Max

from . import mailer
from .drilling_info_not_entered import XLSX, _workbook, recipients_for_rig
from .drilling_info_not_entered import active_rigs as _open_rigs
from .drilling_info_status import SUBTYPES
from .models import DrillingDtl, EmailLog, HazardCard, MstRig, ProjectContractDtl, RigToEmailMapping
from .notification_triggers import resolve_alert_recipients_detailed
from .report_job import ReportMail, ScheduledReportJob

JOB_KEY = "hazard_not_entered"
ENTITY_KEY = "automation"
ACTION = "send_hazard_not_entered_mail"
TRIGGER_CODE = "auto.hazard_not_entered"
ALERT_NAME = "Hazard Card Not Entered"
ALERT_SUBJECT = "Hazard Card Not Entered."
DEFAULT_WINDOW = 7
REPEAT_DAYS = 3  # after the first mail, again every this many days while the rig is still without a hazard card
FIRST_RECIPIENT_EMAIL = "Amit.katiyar@seros.co.in"  # the alert's main reviewer when the alert is created by ensure_setup
SEND_HOUR = 17


def active_rigs(today, window=DEFAULT_WINDOW):
    """[rig id] of the rigs that are working: drilling rigs (sub-type 2 and 3, as Drilling Info Status) whose latest project line is open AND that entered a daily drilling
    report in the last `window` days. This is the same idea of "active" as the Rig Utilisation dashboard (a rig that reported in the period): a rig with an open project line
    but no drilling report for weeks (idle, stacked, or a placeholder) is not asked for hazard cards."""
    open_rigs = set(_open_rigs(today)) & set(MstRig.objects.filter(rig_subtype_id__in=SUBTYPES).values_list("rig_id", flat=True))
    back = today - datetime.timedelta(days=window)
    reporting = set(DrillingDtl.objects.filter(rig_id__in=open_rigs, drilling_dtl_dt__gte=back, drilling_dtl_dt__lte=today).values_list("rig_id", flat=True))
    return sorted(open_rigs & reporting)


def window_days(alert):
    w = alert.alert_window if alert is not None else None
    return w if w and w >= 1 else DEFAULT_WINDOW


def _label(rig):
    return f"Hazard Card Not Entered: {rig}"[:200]


def last_entries(rig_ids):
    """{rig id: date the newest hazard card of the rig was entered} for the rigs that have one (cards marked deleted do not count)."""
    rows = HazardCard.objects.filter(rig_id__in=rig_ids).exclude(marked_as_deleted="Y").values("rig_id").annotate(last=Max("cr_dt"))
    return {r["rig_id"]: r["last"].date() for r in rows if r["last"] is not None}


def project_starts(rig_ids):
    """{rig id: start of the rig's latest open project line}."""
    latest = {}
    for ln in ProjectContractDtl.objects.filter(rig_id__in=rig_ids, rig_active_to__isnull=True, contract__prj_end_dt__isnull=True):
        cur = latest.get(ln.rig_id)
        if cur is None or (ln.rig_active_from, ln.pk) > (cur.rig_active_from, cur.pk):
            latest[ln.rig_id] = ln
    return {rid: ln.rig_active_from for rid, ln in latest.items()}


def last_mail_dates(rig_names):
    """{rig name: date of the last successful mail about the rig}."""
    out = {}
    for label, sent in EmailLog.objects.filter(trigger__in=[_label(n) for n in rig_names], trigger_code=TRIGGER_CODE, success=True).values_list("trigger", "sent_dt"):
        d = sent.date() if hasattr(sent, "date") else sent
        if label not in out or d > out[label]:
            out[label] = d
    return {n: out.get(_label(n)) for n in rig_names}


def flagged_rigs(today, window):
    """[dict] one per active rig with no hazard card entered for `window` days, in rig order: rig_id, rig, last (date of the last entry or None), since (the date the gap
    counts from: the last entry, or the project line's start when that is later or there is none), days (the gap), mailed (date of the last mail about the rig, or None),
    due (True when a mail is due today: first day of the gap, or REPEAT_DAYS since the last mail of this gap)."""
    ids = active_rigs(today, window)
    names = dict(MstRig.objects.filter(pk__in=ids).values_list("rig_id", "rig_name"))
    last, starts, mails = last_entries(ids), project_starts(ids), last_mail_dates(list(names.values()))
    out = []
    for rid in ids:
        entry = last.get(rid)
        start = starts.get(rid)
        since = max([d for d in (entry, start) if d is not None], default=None)
        if since is None:
            continue
        days = (today - since).days
        if days < window:
            continue
        rig = names[rid]
        mailed = mails.get(rig)
        in_this_gap = mailed is not None and mailed >= since  # a mail before the last entry belongs to an earlier gap
        due = (not in_this_gap) or (today - mailed).days >= REPEAT_DAYS
        out.append({"rig_id": rid, "rig": rig, "last": entry, "since": since, "days": days, "mailed": mailed if in_this_gap else None, "due": due})
    out.sort(key=lambda r: r["rig"].lower())
    return out


def _page(r):
    last = f"{r['last']:%d %b %Y}" if r["last"] else "none on record"
    return (
        "<div style=\"font-family:Verdana,Tahoma,Arial,sans-serif;font-size:13px\">"
        "<p style=\"color:#e00707;margin:0 0 4px\">SerosIS Auto Alert</p><br/>"
        f"<p style=\"color:#0715cd;margin:0 0 14px\">Hazard cards have not been entered for Rig : {_html.escape(r['rig'])}</p>"
        f"<p style=\"margin:0 0 4px\">Last hazard card entered in the system: <b>{last}</b></p>"
        f"<p style=\"margin:0 0 14px\">Days without an entry: <b>{r['days']}</b></p>"
        "<p style=\"margin:0 0 14px\">Please enter the hazard cards raised on the rig. This mail is repeated every "
        f"{REPEAT_DAYS} days until a hazard card is entered.</p>"
        "<p style=\"margin:28px 0 0\">* This is an automated mail. Please do not reply.</p></div>"
    )


def _text(r):
    last = f"{r['last']:%d %b %Y}" if r["last"] else "none on record"
    return (
        f"SerosIS Auto Alert\n\nHazard cards have not been entered for Rig : {r['rig']}\nLast hazard card entered in the system: {last}\nDays without an entry: {r['days']}\n\n"
        f"Please enter the hazard cards raised on the rig. This mail is repeated every {REPEAT_DAYS} days until a hazard card is entered.\n\n* This is an automated mail. Please do not reply."
    )


class HazardNotEnteredJob(ScheduledReportJob):
    key = JOB_KEY
    name = "Hazard Card Not Entered"
    report_name = "Hazard Card Not Entered"
    description = "One mail per active rig with no hazard card entered for 7 days (then every 3 days), to the rig's own recipients and the alert's."
    trigger_entity = ENTITY_KEY
    trigger_action = ACTION
    trigger_code = TRIGGER_CODE
    uses_rig_recipients = True  # the preview and the pages also list / link Rig Alert Recipients

    def build(self, alert, now):
        """The summary of what is flagged now (the preview and the tests); `due` rigs are the ones a run today would mail."""
        today = now.date()
        rigs = flagged_rigs(today, window_days(alert))
        rows = []
        for r in rigs:
            rec = recipients_for_rig(alert.alert_id, r["rig_id"], today)
            rows.append([r["rig"], r["last"], r["days"], r["mailed"], "Yes" if r["due"] else "No (reminded recently)", "; ".join(rec["to"]), "; ".join(rec["cc"]), "; ".join(rec["bcc"])])
        sheet = _workbook("Hazard not entered", ["Rig", "Last hazard card entered", "Days without entry", "Last mailed", "Mail due today", "To", "Cc", "Bcc"], rows, "Every active rig has entered a hazard card in the window: nothing would be sent.")
        due = [r["rig"] for r in rigs if r["due"]]
        summary = f"{len(rigs)} rig(s) without a hazard card for {window_days(alert)}+ days, {len(due)} due a mail today: {', '.join(due)}" if rigs else "Every active rig has a recent hazard card: nothing sent"
        return ReportMail(alert.mail_subject or ALERT_SUBJECT, "", "", [(f"Hazard_Card_Not_Entered_{now:%d_%m_%Y}.xlsx", sheet, XLSX)], not due, summary)

    def preview_mails(self, alert, now):
        """The test: one real mail per rig due today. When none is due, one EXAMPLE mail for the longest-waiting flagged rig (or the first active rig), so the mail can still be seen."""
        today = now.date()
        base = (alert.mail_subject or ALERT_SUBJECT).strip()
        rigs = [r for r in flagged_rigs(today, window_days(alert)) if r["due"]]
        example = False
        if not rigs:
            example = True
            flagged = sorted(flagged_rigs(today, window_days(alert)), key=lambda r: -r["days"])
            if flagged:
                rigs = flagged[:1]
            else:
                ids = active_rigs(today, window_days(alert))[:1]
                rigs = [{"rig_id": i, "rig": MstRig.objects.get(pk=i).rig_name, "last": None, "since": today, "days": window_days(alert), "mailed": None, "due": True} for i in ids]
        out = []
        for r in rigs:
            rec = recipients_for_rig(alert.alert_id, r["rig_id"], today)
            subject = f"{base} - {r['rig']}" + (" (example: no rig is due a mail right now)" if example else "")
            out.append(ReportMail(subject, _page(r), _text(r), [], False, f"mail for {r['rig']}", to=rec["to"], cc=rec["cc"], bcc=rec["bcc"]))
        return out

    def recipients_detailed(self, as_of=None, alert=None, base=None):
        a = alert or self.alert()
        if not a:
            return []
        as_of = as_of or datetime.date.today()
        out = list(base) if base is not None else resolve_alert_recipients_detailed(a.alert_id, as_of)
        rows = [r for r in RigToEmailMapping.objects.filter(alert_id=a.alert_id, addressee_type__in=["T", "C", "B"], from_dt__lte=as_of).select_related("user") if (r.to_dt is None or r.to_dt >= as_of) and (r.user.user_email or "").strip()]
        names = dict(MstRig.objects.filter(pk__in={r.rig_id for r in rows}).values_list("rig_id", "rig_name"))
        kind = {"T": "to", "C": "cc", "B": "bcc"}
        for r in rows:
            out.append({"type": kind[r.addressee_type], "email": r.user.user_email.strip(), "name": (r.user.user_name or "").strip(), "source": f"Rig Alert Recipients ({names.get(r.rig_id, 'any rig')})", "from": r.from_dt, "to_date": r.to_dt})
        return out

    def _blockers(self, setup, now):
        if not setup["trigger_found"] or not setup["trigger_active"]:
            return f"The trigger for the {self.report_name} is missing or switched off."
        if not setup["alert"]["active"]:
            return f"The alert '{setup['alert']['name']}' is switched off. Tick Active on it in Masters > Alert Details."
        return ""

    def send_report(self, alert, setup, now, designated=True, fresh=False):
        """Sends one mail per rig that is due. Returns (error, result, mail) as the base class does; `result` is that of the last mail sent (None when nothing was sent).
        `fresh` (Send now) mails every flagged rig, even one reminded recently, but still not twice on the same day."""
        error = self._blockers(setup, now)
        if error:
            return error, None, None
        today = now.date()
        rigs = flagged_rigs(today, window_days(alert))
        base_subject = (alert.mail_subject or ALERT_SUBJECT).strip()
        sent, waiting, problems, last, all_to = [], [], [], None, []
        for r in rigs:
            rig = r["rig"]
            if r["mailed"] == today:
                waiting.append(rig)  # mailed by an earlier try today: not again
                continue
            if not r["due"] and not fresh:
                waiting.append(rig)  # reminded less than REPEAT_DAYS ago
                continue
            rec = recipients_for_rig(alert.alert_id, r["rig_id"], today)
            if not rec["to"]:
                problems.append(f"{rig}: no To address (set one in Masters > Rig Alert Recipients or Alert To Users)")
                continue
            try:
                res = mailer.send_scheduled_email(
                    f"{base_subject} - {rig}", _page(r), _text(r), to=rec["to"], cc=rec["cc"], bcc=rec["bcc"], from_name=setup["from_name"], trigger=_label(rig),
                    trigger_code=TRIGGER_CODE, designated=designated, alert_id=alert.alert_id, env_account=False,
                )
            except Exception as exc:  # one rig's mail that cannot be built must not stop the other rigs
                problems.append(f"{rig}: {type(exc).__name__}: {exc}")
                continue
            if res["ok"]:
                sent.append(rig)
                last = res
                all_to += rec["to"] + rec["cc"] + [f"bcc:{a}" for a in rec["bcc"]]
            else:
                problems.append(f"{rig}: {res['error'] or 'the mail could not be sent'}")
        if last is not None:
            last = {**last, "recipients": ", ".join(dict.fromkeys(all_to))}
        parts = [f"{len(rigs)} rig(s) without a hazard card for {window_days(alert)}+ days: {', '.join(r['rig'] for r in rigs)}" if rigs else "Every active rig has a recent hazard card: nothing sent"]
        if sent:
            parts.append(f"mailed: {', '.join(sent)}")
        if waiting:
            parts.append(f"not due today: {', '.join(waiting)}")
        mail = ReportMail(base_subject, "", "", [], not sent, " · ".join(parts)[:280])
        if problems:
            return "; ".join(problems), last, mail
        return "", last, mail


JOB = HazardNotEnteredJob()


def ensure_setup(alert_id=None, alert_name=ALERT_NAME):
    """Creates the scheduler's job row, the alert (when there is none of that name; Window 7, every 1 day at 17:00, Next Mail tomorrow, Amit Katiyar as To) and the trigger
    row that connects the mail to it. Safe to run again: nothing that exists is changed."""
    from django.utils import timezone

    from .models import MailAlertDtl, MailAlertToUser, MstUser, NotificationTrigger, SchedJob

    did = []
    SchedJob.objects.get_or_create(job_key=JOB_KEY, defaults={"name": JOB.name, "enabled": "Y"})
    alert = MailAlertDtl.objects.filter(pk=alert_id).first() if alert_id else MailAlertDtl.objects.filter(alert_name__iexact=alert_name).order_by("alert_id").first()
    now = timezone.now()
    if alert is None and not alert_id:
        tomorrow = datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time(0, 0))
        alert = MailAlertDtl.objects.create(
            alert_type="S", alert_category="A", alert_name=alert_name, alert_window=DEFAULT_WINDOW, alert_freq=1, mail_subject=ALERT_SUBJECT,
            particulars="No hazard card entered for an active rig in 7 days", next_mail_dt=tomorrow, start_time=SEND_HOUR, alert_active="Y", cr_user_id=0, cr_dt=now,
        )
        did.append(f"alert {alert.alert_id} '{alert.alert_name}' created (window {DEFAULT_WINDOW}, every day at {SEND_HOUR}:00, Next Mail {tomorrow:%d %b %Y})")
    if alert is not None and not MailAlertToUser.objects.filter(alert_id=alert.alert_id).exists():
        user = MstUser.objects.filter(user_email__iexact=FIRST_RECIPIENT_EMAIL, user_active="Y").first()
        if user is not None:
            MailAlertToUser.objects.create(alert_id=alert.alert_id, user_id=user.user_id, email_addr=user.user_email, addressee_type="T", read_receipt="N", mail_alert_from=now.date(), cr_user_id=0, cr_dt=now)
            did.append(f"{user.user_name.strip()} added as To")
    if alert is not None and not NotificationTrigger.objects.filter(entity_key=ENTITY_KEY, action=ACTION).exists():
        NotificationTrigger.objects.create(entity_key=ENTITY_KEY, action=ACTION, alert=alert, notification_trigger_active="Y", cr_user_id=0, cr_dt=now)
        did.append(f"trigger row created for alert {alert.alert_id} ({alert.alert_name})")
    return did
