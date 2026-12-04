"""Checks the joiner journey strip (hr/journey.py and /api/hr/fs-applicants/<id>/journey/) and the Employee list's handling of applicants already linked to an employee.

    cd backend
    .venv/bin/python scripts/check_joiner_journey.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from hr.journey import journey_for
from hr.models import FsNewApplDtl

FAILED = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(label)


def stage(**filters):
    a = FsNewApplDtl.objects.select_related("offer_letter").filter(**filters).first()
    return (a, journey_for(a)) if a else (None, None)


def run():
    a, j = stage(offer_letter__isnull=True, fs_emp__isnull=True, fs_new_appl_status="N")
    if a:
        check("no letter: step 2, next is creating the letter for this applicant", j["stage"] == 2 and j["next"]["to"].endswith(f"/offer-letters/new?applicant={a.pk}"), j)
    a, j = stage(offer_letter__cr_status="F", offer_letter__l1_approval_status="A", offer_letter__offer_letter_status__in=["", "N"], offer_letter__response_status="N", fs_emp__isnull=True)
    if a:
        check("approved, not sent: step 4, next is the print page", j["stage"] == 4 and "/print-offer-letters/" in j["next"]["to"], j)
    a, j = stage(offer_letter__response_status="A", fs_emp__isnull=True, fs_new_appl_status="A")
    if a:
        check("accepted, not joined: step 6, next is Make employee", j["stage"] == 6 and j["next"]["label"] == "Make employee", j)
    a, j = stage(offer_letter__cr_status="F", offer_letter__l1_approval_status="A", offer_letter__offer_letter_status="S", offer_letter__response_status="N", fs_emp__isnull=True)
    if a:
        check("sent, no answer yet: step 5, waiting for the applicant", j["stage"] == 5 and not j["ended"], j)
    a, j = stage(fs_emp__isnull=False)
    if a:
        check("linked to an employee counts as joined", j["stage"] == 6 and all(s["state"] == "done" for s in j["steps"]), j)
    a, j = stage(offer_letter__response_status="D")
    if a:
        check("declined: ended, no next step", j["ended"] and j["next"] is None, j)
    a, j = stage(offer_letter__cr_status="F", offer_letter__l1_approval_status="N", fs_emp__isnull=True)
    if a:
        check("awaiting the approver: step 3", j["stage"] == 3, j)

    from django.contrib.auth import get_user_model
    from rest_framework.test import APIClient

    from core.models import UserProfile

    user = get_user_model().objects.filter(username="journey_admin").first() or get_user_model().objects.create_user(username="journey_admin", password="x", is_superuser=True, is_staff=True)
    UserProfile.objects.get_or_create(user_login_id="journey_admin", defaults={"user_id": 999998, "is_app_admin": True})
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(user)
    try:
        any_a = FsNewApplDtl.objects.first()
        r = c.get(f"/api/hr/fs-applicants/{any_a.pk}/journey/")
        check("the endpoint answers with steps and a message", r.status_code == 200 and len(r.json()["steps"]) == 6 and r.json()["message"], r.content[:200])
        waiting = c.get("/api/hr/fs-employees/?status=A&page_size=500").json()
        rows = waiting.get("results", waiting)
        check("the waiting list holds nobody who is already an employee", all(not x["fs_emp"] for x in rows), [x["fs_new_appl_id"] for x in rows if x["fs_emp"]][:5])
        joined = c.get("/api/hr/fs-employees/?status=J&page_size=500").json()
        jr = joined.get("results", joined)
        check("the joined list shows them as Joined", jr and all(x["status_label"] == "Joined" for x in jr))
    finally:
        UserProfile.objects.filter(user_login_id="journey_admin").delete()
        get_user_model().objects.filter(username="journey_admin").delete()


if __name__ == "__main__":
    run()
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
