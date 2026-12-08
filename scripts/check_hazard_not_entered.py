"""Checks the Hazard Card Not Entered mail (new alert): which rigs are flagged (active rig, no hazard card ENTERED for the window; deleted cards and a new project
line's first days do not count), the first-day-then-every-3-days cadence from the Email Log (and a card entered in between starting a fresh gap), who each rig's mail goes
to (the rig's Rig Alert Recipients such as its HSE person as Cc, plus Amit Katiyar from the alert), the mail, no double mail on the same day, a rig with no To address,
and the setup command. A fake mail server is used and everything in the database is rolled back.

    cd backend
    .venv/bin/python scripts/check_hazard_not_entered.py
"""
import datetime, os, shutil, sys, tempfile, django
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TMP = tempfile.mkdtemp(prefix="hazard_not_entered_check_")
os.environ["LOG_DIR"] = os.path.join(TMP, "logs")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings"); django.setup()
from django.conf import settings
from django.db import transaction
from core import hazard_not_entered as hn, mailer, scheduler
from core.models import EmailLog, HazardCard, MailAlertDtl, MailAlertToUser, MstRig, MstUser, NotificationTrigger, RigToEmailMapping, SchedItem

sent = []


def fake_deliver(subject, html, text, to, cc, bcc, from_name, smtp, inline_images, attachments=None):
    sent.append({"subject": subject, "html": html, "to": to, "cc": cc, "bcc": bcc})


mailer._deliver = fake_deliver
settings.EMAIL_HOST = "smtp.default.test"
settings.SCHEDULER_ERROR_MAIL_TO = ["it@example.test"]
from core import mail_settings; mail_settings._CACHE.update(at=float("inf"), row=None)


class Rollback(Exception):
    pass


fails = []


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"  {detail}" if not cond else ""))
    if not cond:
        fails.append(name)


D, DT = datetime.date, datetime.datetime
NOW = DT(2026, 12, 9, 17, 0, 5)
TODAY = NOW.date()
JOB = hn.JOB


def days_ago(n):
    return TODAY - datetime.timedelta(days=n)


def run(alert, now=NOW, fresh=False):
    res = JOB.send_report(alert, JOB.get_setup(now.date()), now, fresh=fresh)
    EmailLog.objects.filter(trigger_code=hn.TRIGGER_CODE, sent_dt__date=datetime.date.today()).update(sent_dt=now)  # the log stamps the real clock; the check runs on its own day
    return res


try:
    with transaction.atomic():
        SchedItem.objects.filter(job_key=hn.JOB_KEY).delete()
        NotificationTrigger.objects.filter(entity_key="automation", action=hn.ACTION).delete()
        old = MailAlertDtl.objects.filter(alert_name=hn.ALERT_NAME)  # the alert exists once set up on this database: the check starts from none and rolls back
        MailAlertToUser.objects.filter(alert__in=old).delete(); RigToEmailMapping.objects.filter(alert__in=old).delete(); NotificationTrigger.objects.filter(alert__in=old).delete(); old.delete()
        EmailLog.objects.filter(trigger_code=hn.TRIGGER_CODE).delete()

        print("A. setup")
        did = hn.ensure_setup()
        a = MailAlertDtl.objects.get(alert_name=hn.ALERT_NAME)
        ok("the setup makes the alert: window 7, every day, 17:00, active, subject", a.alert_window == 7 and a.alert_freq == 1 and a.start_time == 17 and a.alert_active == "Y" and a.mail_subject == hn.ALERT_SUBJECT and a.next_mail_dt.date() > datetime.date.today() - datetime.timedelta(days=1), str(did))
        amit = MailAlertToUser.objects.filter(alert_id=a.alert_id, addressee_type="T").first()
        ok("Amit Katiyar is its To recipient", amit is not None and "katiyar" in amit.email_addr.lower(), str(did))
        ok("the trigger row connects the mail to the alert, once", NotificationTrigger.objects.filter(entity_key="automation", action=hn.ACTION, alert_id=a.alert_id).count() == 1 and hn.ensure_setup() == [])
        ok("the job is registered with the scheduler", scheduler.JOBS.get(hn.JOB_KEY) is JOB)
        ok("the window is the alert's, 7 when it is 0", hn.window_days(a) == 7 and hn.window_days(MailAlertDtl(alert_window=0)) == 7 and hn.window_days(MailAlertDtl(alert_window=10)) == 10)

        real_active = hn.active_rigs(datetime.date.today(), 7)
        from core.models import DrillingDtl
        ok("only rigs that entered a drilling report in the last 7 days are active (real data)", all(DrillingDtl.objects.filter(rig_id=r, drilling_dtl_dt__gte=datetime.date.today() - datetime.timedelta(days=7)).exists() for r in real_active) and 1 <= len(real_active) <= 8, str(real_active))
        print("B. which rigs are flagged (the rigs and their entries are set by hand)")
        rigs = list(MstRig.objects.order_by("rig_id")[:5])
        r1, r2, r3, r4, r5 = (r.rig_id for r in rigs)
        names = {r.rig_id: r.rig_name for r in rigs}
        entries = {r1: days_ago(3), r2: days_ago(7), r3: days_ago(20), r4: None, r5: None}
        starts = {r1: days_ago(300), r2: days_ago(300), r3: days_ago(300), r4: days_ago(300), r5: days_ago(2)}
        hn.active_rigs = lambda today, window=7: sorted(entries)
        hn.last_entries = lambda ids: {k: v for k, v in entries.items() if v is not None and k in ids}
        hn.project_starts = lambda ids: {k: v for k, v in starts.items() if k in ids}
        fl = {x["rig_id"]: x for x in hn.flagged_rigs(TODAY, 7)}
        ok("a card entered 3 days ago is not flagged", r1 not in fl)
        ok("a card entered exactly 7 days ago is flagged on day 7", r2 in fl and fl[r2]["days"] == 7)
        ok("a rig with no card ever is flagged once its project line is older than the window; a new rig is not", r4 in fl and fl[r4]["last"] is None and r5 not in fl)
        ok("the gap of a rig with an old card counts from that card", fl[r3]["days"] == 20 and fl[r3]["last"] == days_ago(20))
        ok("the first flag is due today", all(x["due"] and x["mailed"] is None for x in fl.values()))
        sample = HazardCard.objects.exclude(marked_as_deleted="Y").order_by("-cr_dt").first()
        rid = sample.rig_id
        del hn.last_entries  # back to the real function (module attribute set above shadows it)
        import importlib; importlib.reload(hn)
        real = hn.last_entries([rid])
        ok("the real last entry of a rig is the newest cr_dt of its cards not marked deleted", real[rid] == HazardCard.objects.filter(rig_id=rid).exclude(marked_as_deleted="Y").order_by("-cr_dt").first().cr_dt.date())
        HazardCard.objects.filter(rig_id=rid, cr_dt__gte=datetime.datetime.combine(real[rid], datetime.time())).update(marked_as_deleted="Y")
        after = hn.last_entries([rid]).get(rid)
        ok("marking the newest card deleted moves the last entry back (or none)", after is None or after < real[rid])
        # the rest runs on the controlled data again
        JOB = hn.JOB
        hn.active_rigs = lambda today, window=7: sorted(entries)
        hn.last_entries = lambda ids: {k: v for k, v in entries.items() if v is not None and k in ids}
        hn.project_starts = lambda ids: {k: v for k, v in starts.items() if k in ids}

        print("C. who gets a rig's mail")
        users = list(MstUser.objects.filter(user_id__gt=0, user_active="Y").exclude(user_email__isnull=True).exclude(user_email="").order_by("user_id")[:3])
        hse, other = users[0], users[1]
        RigToEmailMapping.objects.create(rig_id=r2, user=hse, alert_id=a.alert_id, addressee_type="C", from_dt=D(2026, 1, 1), cr_user_id=0, cr_dt=NOW)
        RigToEmailMapping.objects.create(rig_id=r3, user=other, alert_id=a.alert_id, addressee_type="C", from_dt=D(2026, 1, 1), cr_user_id=0, cr_dt=NOW)
        rec2 = hn.recipients_for_rig(a.alert_id, r2, TODAY)
        ok("the rig's own group (its HSE person) is Cc, Amit is To", hse.user_email.strip() in rec2["cc"] and any("katiyar" in e.lower() for e in rec2["to"]), str(rec2))
        ok("another rig's group is not on this rig's mail", other.user_email.strip() not in rec2["cc"] + rec2["to"] + rec2["bcc"])

        print("D. first day, then every 3rd day")
        sent.clear()
        err, res, mail = run(a)
        ok("day 1 of the gap: every flagged rig is mailed once (rigs 2, 3 and 4)", err == "" and len(sent) == 3, f"{err} {len(sent)}")
        m = next(x for x in sent if names[r2] in x["subject"])
        ok("subject is the alert's with the rig; the body names the rig, the last entry and the days; Cc has the HSE person", m["subject"] == f"Hazard Card Not Entered. - {names[r2]}" and f"{days_ago(7):%d %b %Y}" in m["html"] and "<b>7</b>" in m["html"] and "SerosIS Auto Alert" in m["html"] and hse.user_email.strip() in m["cc"], m["html"][:200])
        m4 = next(x for x in sent if names[r4] in x["subject"])
        ok("a rig with no card on record says so", "none on record" in m4["html"])
        sent.clear()
        err, res, mail = run(a, NOW + datetime.timedelta(hours=1))
        ok("a repeat run on the same day mails nobody twice", err == "" and not sent and "not due today" in mail.summary, mail.summary)
        for d, expect in ((1, 0), (2, 0), (3, 3)):
            sent.clear()
            day = NOW + datetime.timedelta(days=d)
            for k in entries:
                if entries[k] is not None:
                    pass
            err, res, mail = run(a, day)
            ok(f"{d} day(s) after the first mail: {'every rig is reminded again' if expect else 'nobody is mailed'}", err == "" and len(sent) == expect, f"{err} {len(sent)}")
        print("E. a card entered in between starts a new gap")
        entries[r2] = TODAY + datetime.timedelta(days=4)  # a card entered, then 7 days with none
        sent.clear()
        err, res, mail = run(a, NOW + datetime.timedelta(days=5))
        ok("after a card is entered the rig is not mailed", not any(names[r2] in x["subject"] for x in sent))
        sent.clear()
        err, res, mail = run(a, NOW + datetime.timedelta(days=11))
        ok("when the next gap reaches 7 days the rig is mailed at once, not held back by the old gap's mail", any(names[r2] in x["subject"] for x in sent), str([x["subject"] for x in sent]))
        sent.clear()
        err, res, mail = run(a, NOW + datetime.timedelta(days=11), fresh=True)
        ok("Send now still does not mail the same rig twice on one day", not any(names[r2] in x["subject"] for x in sent))

        print("F. no To address, switched off, preview, download")
        MailAlertToUser.objects.filter(alert_id=a.alert_id, addressee_type="T").delete()
        EmailLog.objects.filter(trigger_code=hn.TRIGGER_CODE).delete()
        sent.clear()
        err, res, mail = run(a, NOW)
        ok("a rig with no To address is reported and not mailed", "no To address" in err and not sent, err)
        MailAlertDtl.objects.filter(pk=a.pk).update(alert_active="")
        err, res, mail = run(MailAlertDtl.objects.get(pk=a.pk))
        ok("an alert that is not active sends nothing and says why", "switched off" in err)
        MailAlertDtl.objects.filter(pk=a.pk).update(alert_active="Y")
        MailAlertToUser.objects.create(alert_id=a.alert_id, user_id=hse.user_id, email_addr=hse.user_email, addressee_type="T", read_receipt="N", mail_alert_from=D(2026, 1, 1), cr_user_id=0, cr_dt=NOW)
        pm = JOB.preview_mails(MailAlertDtl.objects.get(pk=a.pk), NOW)
        ok("the test makes real mails with a body", len(pm) >= 1 and all(m.html and m.text and "SerosIS Auto Alert" in m.html for m in pm))
        dl = JOB.build(MailAlertDtl.objects.get(pk=a.pk), NOW)
        ok("Download report is an Excel file with the flagged rigs", len(dl.attachments) == 1 and dl.attachments[0][0].startswith("Hazard_Card_Not_Entered") and dl.attachments[0][0].endswith(".xlsx"))
        ok("the Report Mails preview lists the rig rows too", any(e["source"].startswith("Rig Alert Recipients") for e in JOB.recipients_detailed(TODAY, alert=MailAlertDtl.objects.get(pk=a.pk))))
        raise Rollback
except Rollback:
    pass
shutil.rmtree(TMP, ignore_errors=True)
print("\nFAILED: " + ", ".join(fails) if fails else "\nall checks passed")
sys.exit(1 if fails else 0)
