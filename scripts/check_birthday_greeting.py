"""Checks the birthday celebration (POST /api/birthday-greeting/claim/): shows on the birthday, once a year only, never on other days,
29 February in a non-leap year, no date of birth, and nobody can claim another person's. Rolled back at the end.

    cd backend
    .venv/bin/python scripts/check_birthday_greeting.py
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
from unittest import mock

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from rest_framework.test import APIClient

from core import birthday_greeting as bg
from core.models import MstUser, UserBirthdayGreeting, UserProfile

FAILS = []


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def make(login, dob, full="priya kumar sharma"):
    mst = MstUser.objects.create(user_name=full, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                 cr_dt=timezone.now(), user_email=f"{login}@example.com", date_of_birth=dob)
    UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
    return mst, c


def claim(client, day):
    """Asks as if it were `day` (the clock is read through timezone.now() in the view)."""
    fake = datetime.datetime.combine(day, datetime.time(9, 0))
    with mock.patch.object(bg.timezone, "now", return_value=fake):
        return client.post("/api/birthday-greeting/claim/").json()


def run():
    d = datetime.date
    ok("same day and month matches", bg.is_birthday(d(1990, 6, 15), d(2026, 6, 15)))
    ok("another day does not", not bg.is_birthday(d(1990, 6, 15), d(2026, 6, 16)))
    ok("no date of birth never matches", not bg.is_birthday(None, d(2026, 6, 15)))
    ok("29 Feb is celebrated on 28 Feb in a non-leap year", bg.is_birthday(d(1992, 2, 29), d(2027, 2, 28)) and not bg.is_birthday(d(1992, 2, 29), d(2027, 3, 1)))
    ok("29 Feb is on 29 Feb in a leap year, not 28", bg.is_birthday(d(1992, 2, 29), d(2028, 2, 29)) and not bg.is_birthday(d(1992, 2, 29), d(2028, 2, 28)))
    ok("first name is tidy", bg.first_name("  priya kumar sharma ") == "Priya" and bg.first_name("") == "")

    m, c = make("bg_a", d(1990, 6, 15))
    ok("not on another day", claim(c, d(2026, 6, 14)) == {"show": False})
    ok("no row written on another day", not UserBirthdayGreeting.objects.filter(user_id=m.user_id).exists())
    first = claim(c, d(2026, 6, 15))
    ok("shows on the birthday with the first name", first == {"show": True, "name": "Priya"}, str(first))
    ok("only once that day", claim(c, d(2026, 6, 15)) == {"show": False})
    ok("a second device is the same person: still no", claim(c, d(2026, 6, 15)) == {"show": False})
    ok("shows again the next year", claim(c, d(2027, 6, 15))["show"] is True)

    _m2, c2 = make("bg_b", None)
    ok("no date of birth: nothing", claim(c2, d(2026, 6, 15)) == {"show": False})
    _m3, c3 = make("bg_c", d(1992, 2, 29))
    ok("29 Feb person is greeted on 28 Feb in a non-leap year", claim(c3, d(2027, 2, 28))["show"] is True)
    ok("someone else's birthday is not mine", UserBirthdayGreeting.objects.filter(user_id=m.user_id, greeting_year=2026).count() == 1 and not UserBirthdayGreeting.objects.filter(user_id=_m2.user_id).exists())
    ok("sign-in is required", APIClient(HTTP_HOST="localhost").post("/api/birthday-greeting/claim/").status_code in (401, 403))


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILS:
        print(f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
        sys.exit(1)
    print("\nAll checks passed.")
