"""Checks the one convention on Admin > User Management: the Active flag is the truth and the leaving date follows it.
Making a user Inactive stamps today as the leaving date; making them Active clears it; an active user cannot be saved with a leaving date;
a new user cannot be created with one. Rolled back at the end.

    cd backend
    .venv/bin/python scripts/check_user_status_convention.py
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

from core.models import MstUser, UserProfile

FAILS = []


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def run():
    today = timezone.now().date()
    get_user_model().objects.create_user(username="uc_admin", password="x")
    UserProfile.objects.create(user_id=(UserProfile.objects.order_by("-user_id").first().user_id or 0) + 1, user_login_id="uc_admin", is_app_admin=True)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.get(username="uc_admin"))
    base = "/api/admin/user-management/"

    made = c.post(base + "create/", {"login_id": "uc_new", "name": "Uc New"}, format="json")
    ok("a new user can be created", made.status_code in (200, 201), str(made.content[:120]))
    ok("a new user with a leaving date is refused", c.post(base + "create/", {"login_id": "uc_new2", "name": "Uc New2", "user_to": "2026-01-01"}, format="json").status_code == 400)
    u = MstUser.objects.get(user_login_id="uc_new")
    ok("a new user is active with no leaving date", u.user_active == "Y" and u.user_to is None)

    r = c.post(base + f"{u.user_id}/toggle-active/").json()
    u.refresh_from_db()
    ok("making inactive stamps today as the leaving date", u.user_active == "N" and u.user_to == today and r["user_to"] == str(today), str(r))

    ok("the date can be corrected while inactive", c.post(base + f"{u.user_id}/update/", {"name": "Uc New", "user_type": "E", "user_to": "2026-11-20"}, format="json").status_code == 200)
    u.refresh_from_db()
    ok("the corrected date is kept", u.user_to == datetime.date(2026, 11, 20))

    r = c.post(base + f"{u.user_id}/toggle-active/").json()
    u.refresh_from_db()
    ok("making active clears the leaving date", u.user_active == "Y" and u.user_to is None and r["user_to"] == "", str(r))
    bad = c.post(base + f"{u.user_id}/update/", {"name": "Uc New", "user_type": "E", "user_to": "2026-11-20"}, format="json")
    ok("an active user cannot be saved with a leaving date that has passed", bad.status_code == 400 and "passed" in bad.json().get("error", ""), bad.content[:120])
    future = str(today + datetime.timedelta(days=30))
    okf = c.post(base + f"{u.user_id}/update/", {"name": "Uc New", "user_type": "E", "user_to": future}, format="json")
    u.refresh_from_db()
    ok("an active user can be given a leaving date a month ahead", okf.status_code == 200 and u.user_active == "Y" and str(u.user_to) == future, okf.content[:120])
    from core import user_expiry
    ok("a planned leaver stays active before the date", user_expiry.expire_leavers(today)["deactivated"] == 0 and MstUser.objects.get(pk=u.pk).user_active == "Y")
    ok("a planned leaver stays active on the last day itself", user_expiry.expire_leavers(today + datetime.timedelta(days=30))["deactivated"] == 0)
    ok("the day after the last day the user becomes inactive", user_expiry.expire_leavers(today + datetime.timedelta(days=31))["deactivated"] >= 1 and MstUser.objects.get(pk=u.pk).user_active == "N")
    ok("the leaving date is kept when switched", str(MstUser.objects.get(pk=u.pk).user_to) == future)
    c.post(base + f"{u.user_id}/toggle-active/")  # back to active (clears the date) for the next checks
    ok("the same save without a date works", c.post(base + f"{u.user_id}/update/", {"name": "Uc New Renamed", "user_type": "E"}, format="json").status_code == 200)

    # A legacy inactive user whose flag is blank and who has an old leaving date comes back clean.
    old = MstUser.objects.create(user_name="Uc Old", user_login_id="uc_old", user_active="", user_type_id="E", user_from=datetime.date(2010, 1, 1), user_to=datetime.date(2015, 10, 1),
                                 cr_user_id=1, cr_dt=timezone.now())
    c.post(base + f"{old.user_id}/toggle-active/")
    old.refresh_from_db()
    ok("a blank-flag leaver made active has no leaving date", old.user_active == "Y" and old.user_to is None)
    c.post(base + f"{old.user_id}/toggle-active/")
    old.refresh_from_db()
    ok("made inactive again, today is stamped", old.user_active == "N" and old.user_to == today)


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILS:
        print(f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
        sys.exit(1)
    print("\nAll checks passed.")
