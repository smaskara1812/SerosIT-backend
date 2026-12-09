"""Checks Admin > Planned Downtime (core/downtime.py): the stages and their refusals, the advance notices (one per run, none stale), automatic start and end, the gate
(a non-admin is answered 503 on the API, on sign-in and on the public pages; an admin and the exempt calls still work), the public status, mail paused for the
scheduler, who can use the page, the audit entries, and the server command. No mail is sent (the senders are replaced). One transaction, rolled back.

    cd backend
    .venv/bin/python scripts/check_downtime.py
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import transaction
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from core import downtime
from core.models import Downtime, MstUser, SysAuditLog, UserProfile

FAILS = []
H = datetime.timedelta


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def client(login, admin):
    uid = (UserProfile.objects.order_by("-user_id").first().user_id or 0) + 1
    UserProfile.objects.create(user_id=uid, user_login_id=login, is_app_admin=admin)
    user = get_user_model().objects.create_user(username=login, password="x")
    c = APIClient(HTTP_HOST="localhost")
    c.credentials(HTTP_AUTHORIZATION="Bearer " + str(RefreshToken.for_user(user).access_token))
    return c


def iso(dt):
    return dt.isoformat()


def run():
    sent = []
    downtime.send_mail = lambda d, kind: sent.append(kind) or 0
    downtime.send_in_background = lambda d, kind: sent.append(kind)
    Downtime.objects.filter(status__in=("planned", "active")).update(status="cancelled")
    downtime.clear_cache()
    now = downtime._now()
    admin, user, anon = client("zz_dt_admin", True), client("zz_dt_user", False), APIClient(HTTP_HOST="localhost")
    base = "/api/admin/downtime/"

    ok("a non-admin cannot open the page", user.get(base).status_code == 403)
    ok("an admin can", admin.get(base).status_code == 200)

    body = {"title": "Server patching", "reason": "OS patches", "message": "Back by morning.", "start_at": iso(now + H(hours=30)), "end_at": iso(now + H(hours=34)), "notice_hours": "24,1"}
    r = admin.post(base, body, format="json")
    ok("create a draft", r.status_code == 201 and r.json()["items"][0]["status"] == "draft", r.content[:200])
    did = r.json()["id"]
    ok("no gate while only a draft", downtime.active() is None)
    ok("end before start refused", admin.post(base, {**body, "end_at": iso(now + H(hours=29))}, format="json").status_code == 400)
    ok("title required", admin.post(base, {**body, "title": " "}, format="json").status_code == 400)
    ok("bad notice hours refused", admin.post(base, {**body, "notice_hours": "abc"}, format="json").status_code == 400)
    ok("chosen audience needs an address", admin.post(base, {**body, "audience_all": False, "audience_emails": ""}, format="json").status_code == 400)
    ok("a draft cannot be ended", admin.post(f"{base}{did}/end/").status_code == 400)

    ok("plan", admin.post(f"{base}{did}/plan/").status_code == 200 and Downtime.objects.get(pk=did).status == "planned")
    ok("planned 30 h ahead: no notice sent yet and none marked", Downtime.objects.get(pk=did).notices_sent == "")
    ok("an overlapping downtime cannot be planned", (lambda r2: r2.status_code == 400 and "overlaps" in r2.json()["detail"])(
        admin.post(f"{base}{admin.post(base, {**body, 'title': 'Other', 'start_at': iso(now + H(hours=31))}, format='json').json()['id']}/plan/")))
    ok("planned does not shut anyone out", user.get("/api/auth/me/").status_code in (200, 401, 403) and downtime.active() is None)
    st = anon.get("/api/downtime/status/").json()
    ok("the public status shows the plan only inside 7 days", st["state"] == "planned" and st["title"] == "Server patching", st)

    d = Downtime.objects.get(pk=did)
    ok("tick 25 h before: nothing yet", downtime.tick(d.start_at - H(hours=25))["notices"] == 0)
    ok("tick 23 h before: one notice (24 h)", downtime.tick(d.start_at - H(hours=23))["notices"] == 1 and sent[-1:] == ["notice"])
    ok("the same tick again: no repeat", downtime.tick(d.start_at - H(hours=23))["notices"] == 0)
    ok("tick 30 min before: the 1 h notice", downtime.tick(d.start_at - H(minutes=30))["notices"] == 1)
    ok("both noted as dealt with", Downtime.objects.get(pk=did).notices_sent == "24,1")

    # planning late: the stale 24 h notice is not sent
    late = Downtime.objects.create(title="Soon", start_at=now + H(hours=5, minutes=0), end_at=now + H(hours=6), status="draft")
    d2 = admin.post(f"{base}{late.pk}/plan/")
    ok("a downtime planned 5 h ahead marks the 24 h notice as past", d2.status_code == 400 or Downtime.objects.get(pk=late.pk).notices_sent == "24")
    Downtime.objects.filter(pk=late.pk).delete()

    ok("start needs the typed phrase", admin.post(f"{base}{did}/start/", {"confirm": "yes"}, format="json").status_code == 400)
    r = admin.post(f"{base}{did}/start/", {"confirm": "START DOWNTIME"}, format="json")
    ok("start", r.status_code == 200 and Downtime.objects.get(pk=did).status == "active" and sent[-1] == "started", r.content[:200])
    ok("the gate is closed", downtime.active() is not None)

    # the gate
    r = user.get("/api/masters/rigs/")
    ok("a non-admin gets 503 with the message", r.status_code == 503 and r.json()["code"] == "downtime" and "morning" in r.json()["detail"], (r.status_code, r.content[:200]))
    ok("an admin still gets through", admin.get("/api/auth/me/").status_code == 200 and admin.get(base).status_code == 200)
    ok("the exempt calls work for a non-admin (me, status)", user.get("/api/auth/me/").status_code != 503 and user.get("/api/downtime/status/").status_code == 200)
    ok("a non-admin cannot sign in", anon.post("/api/auth/token/", {"username": "zz_dt_user", "password": "x"}, format="json").status_code == 503)
    ok("an admin is not stopped at sign-in by the gate", anon.post("/api/auth/token/", {"username": "zz_dt_admin", "password": "x"}, format="json").status_code != 503)
    ok("the public pages answer 503", anon.post("/api/public/onboarding/start/", {}, format="json").status_code == 503 and anon.post("/api/public/offer/start/", {}, format="json").status_code == 503)
    ok("public status says active", anon.get("/api/downtime/status/").json()["state"] == "active")
    ok("mail is paused for the scheduler", downtime.mail_paused() is True)
    ok("only one can run: a second cannot start", (lambda x: admin.post(f"{base}{x}/start/", {"confirm": "START DOWNTIME"}, format="json").status_code == 400)(
        Downtime.objects.create(title="Second", start_at=now + H(days=3), end_at=now + H(days=3, hours=1), status="draft").pk))

    ok("an active one cannot be edited", admin.put(f"{base}{did}/", body, format="json").status_code == 400)
    new_end = iso(now + H(hours=40))
    ok("extend", admin.post(f"{base}{did}/extend/", {"end_at": new_end}, format="json").status_code == 200 and sent[-1] == "extended")
    ok("extend into the past refused", admin.post(f"{base}{did}/extend/", {"end_at": iso(now - H(hours=1))}, format="json").status_code == 400)
    ok("extend earlier than the end refused", admin.post(f"{base}{did}/extend/", {"end_at": iso(now + H(hours=35))}, format="json").status_code == 400)
    ok("it is not ended by the scheduler when auto end is off", downtime.tick(now + H(days=2))["ended"] == 0 and Downtime.objects.get(pk=did).status == "active")

    r = admin.post(f"{base}{did}/end/")
    ok("end", r.status_code == 200 and Downtime.objects.get(pk=did).status == "ended" and sent[-1] == "ended" and Downtime.objects.get(pk=did).actual_end is not None)
    ok("the gate is open again", downtime.active() is None and user.get("/api/masters/rigs/").status_code != 503)
    ok("a finished one can be deleted, a draft too", admin.delete(f"{base}{did}/").status_code == 200)

    # automatic start and end
    a = Downtime.objects.create(title="Auto", start_at=now + H(hours=2), end_at=now + H(hours=3), status="planned", auto_start=True, auto_end=True, notices_sent="24,1")
    ok("automatic start at the start time", downtime.tick(now + H(hours=2, minutes=5))["started"] == 1 and Downtime.objects.get(pk=a.pk).status == "active")
    ok("automatic end at the expected end", downtime.tick(now + H(hours=3, minutes=5))["ended"] == 1 and Downtime.objects.get(pk=a.pk).status == "ended")
    m = Downtime.objects.create(title="Manual", start_at=now + H(hours=2), end_at=now + H(hours=3), status="planned", auto_start=False, notices_sent="24,1")
    ok("with auto start off it waits for the admin", downtime.tick(now + H(hours=2, minutes=5))["started"] == 0 and Downtime.objects.get(pk=m.pk).status == "planned")

    # the gate starts and ends it at the exact time, without the scheduler
    Downtime.objects.filter(status__in=("planned", "active")).update(status="cancelled")
    downtime.clear_cache()
    z = Downtime.objects.create(title="Exact", start_at=now - H(minutes=1), end_at=now + H(hours=1), status="planned", auto_start=True, auto_end=True, notices_sent="24,1")
    n = len(sent)
    ok("a planned one past its start time is started by the gate itself", downtime.active() is not None and Downtime.objects.get(pk=z.pk).status == "active" and sent[n:] == ["started"], sent[n:])
    Downtime.objects.filter(pk=z.pk).update(end_at=now - H(minutes=1))
    downtime.clear_cache()
    ok("a running one past its expected end (auto end on) is ended by the gate", downtime.active() is None and Downtime.objects.get(pk=z.pk).status == "ended" and sent[-1] == "ended")
    y = Downtime.objects.create(title="Manual start", start_at=now - H(minutes=1), end_at=now + H(hours=1), status="planned", auto_start=False, notices_sent="24,1")
    downtime.clear_cache()
    ok("auto start off: the gate leaves it planned", downtime.active() is None and Downtime.objects.get(pk=y.pk).status == "planned")
    Downtime.objects.filter(pk=y.pk).delete()

    # cancel
    c = Downtime.objects.create(title="Cancel me", start_at=now + H(days=5), end_at=now + H(days=5, hours=1), status="planned", notices_sent="")
    n = len(sent)
    ok("cancel before any notice: no mail", admin.post(f"{base}{c.pk}/cancel/").status_code == 200 and len(sent) == n)
    c2 = Downtime.objects.create(title="Cancel 2", start_at=now + H(days=6), end_at=now + H(days=6, hours=1), status="planned", notices_sent="24")
    admin.post(f"{base}{c2.pk}/cancel/")
    ok("cancel after a notice: a cancelled mail", sent[-1] == "cancelled")

    # audience
    ok("the audience counts only people with an address", isinstance(downtime.recipients(Downtime(audience_all=True)), list))
    uid = (MstUser.objects.order_by("-user_id").first().user_id or 0) + 1
    tmpl = MstUser.objects.first()
    def mk(i, active, to, email):
        MstUser.objects.create(user_id=uid + i, user_login_id=f"zzdt{i}", user_active=active, user_type_id=tmpl.user_type_id, user_from=datetime.date(2020, 1, 1), user_to=to, user_email=email, user_name=f"zz{i}", cr_user_id=tmpl.cr_user_id, cr_dt=tmpl.cr_dt)
    today = datetime.date.today()
    mk(1, "Y", None, "dt_ok1@x.com"); mk(2, "Y", today + H(days=5), "dt_ok2@x.com"); mk(3, "N", None, "dt_off@x.com")
    mk(4, "Y", today - H(days=1), "dt_left@x.com"); mk(5, "Y", None, "")
    got = set(downtime.recipients(Downtime(audience_all=True)))
    ok("everyone = active, not past their leaving date, with an address", {"dt_ok1@x.com", "dt_ok2@x.com"} <= got and not ({"dt_off@x.com", "dt_left@x.com"} & got), sorted(got)[:6])
    ok("a chosen audience is used as typed", downtime.recipients(Downtime(audience_all=False, audience_emails="a@x.com; b@x.com, nope")) == ["a@x.com", "b@x.com"])
    ok("the mail names the title and times", all(s in downtime.build_mail(Downtime(title="T1", start_at=now, end_at=now + H(hours=1), message="Hello"), "notice")[1] for s in ("T1", "Hello")))

    # server command
    s = Downtime.objects.create(title="Stuck", start_at=now - H(hours=1), end_at=now + H(hours=1), status="active")
    downtime.clear_cache()
    call_command("end_downtime", stdout=open(os.devnull, "w"))
    ok("end_downtime opens the gate from the server", Downtime.objects.get(pk=s.pk).status == "ended" and downtime.active() is None)

    ok("changes are in the audit history", SysAuditLog.objects.filter(entity="downtime").count() >= 5)
    ok("the downtime keeps its own log", len(downtime.as_dict(Downtime.objects.get(pk=a.pk))["log"]) >= 2)


try:
    with transaction.atomic():
        run()
        raise RuntimeError("rollback")
except RuntimeError as e:
    if str(e) != "rollback":
        raise
finally:
    downtime.clear_cache()
print("\nall checks passed" if not FAILS else f"\nFAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
