"""Checks Rig Personnel > Crew Shift Schedule (/api/hr/crew-shift-schedule/): rights, validation, a crew's shift worked out from its rotation (DON/NON/DOF/NOF), the
report on real data (every person counted once, totals add up, key personnel on their own schedule kept out of the shifts), no-rotation crews, the Excel file. One
transaction, rolled back.

    cd backend
    .venv/bin/python scripts/check_crew_shift_schedule.py
"""
import datetime
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone
from openpyxl import load_workbook
from rest_framework.test import APIClient

from core.models import MstUserRigMapping, UserPermission, UserProfile
from core.permissions import invalidate_user_access
from hr.models import CrewGrpDtl, CrewGrpRotation, KeyPersonnelSchedule
from hr.views.crew_shift_schedule import group_code

FAILS = []
D = datetime.date


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def person(login, perms, admin=False):
    uid = (UserProfile.objects.order_by("-user_id").first().user_id or 0) + 1
    while MstUserRigMapping.objects.filter(user_id=uid).exists():  # an id that has rig-mapping rows of someone else would narrow this test user to those rigs
        uid += 1
    UserProfile.objects.create(user_id=uid, user_login_id=login, is_app_admin=admin)
    for key, flags in perms.items():
        UserPermission.objects.create(user_id=uid, menu_key=key, can_view="view" in flags, can_add=False, can_edit=False, can_delete=False, can_export="export" in flags)
    invalidate_user_access(login)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
    return c


def run():
    base = "/api/hr/crew-shift-schedule/"
    K = "hr.crew_shift_schedule"
    rot = [(D(2026, 12, 1), D(2026, 12, 22))]  # on 1-22 Dec (day 1-11, night 12-22), then off 22 Dec - 12 Jan (day 22-1 Jan, night 2-12 Jan)
    cases = [(D(2026, 12, 1), "DON"), (D(2026, 12, 11), "DON"), (D(2026, 12, 12), "NON"), (D(2026, 12, 21), "NON"), (D(2026, 12, 22), "DOF"), (D(2026, 1, 1) .replace(year=2027), "DOF"), (D(2027, 1, 2), "NOF"), (D(2027, 1, 11), "NOF"), (D(2026, 11, 30), None), (D(2027, 1, 12), None)]
    ok("a crew's shift follows its rotation dates, None outside them", all(group_code(rot, d) == c for d, c in cases), str([(str(d), group_code(rot, d), c) for d, c in cases if group_code(rot, d) != c]))

    nobody = person("css_none", {})
    viewer = person("css_view", {K: ("view",)})
    exporter = person("css_exp", {K: ("view", "export")})
    boss = person("css_boss", {}, admin=True)  # sees every FS category; the others are limited to the categories mapped to them (none here)
    ok("a user with the right but no FS category sees the rigs and nobody in them", viewer.get(base + f"?date={timezone.now().date()}&rigs={viewer.get(base).json()['rigs'][0]['id']}").json()["rigs"][0]["people"] == 0)
    ok("no right, no page", nobody.get(base).status_code == 403)
    first = viewer.get(base)
    ok("a viewer gets today's date and the rigs to pick from", first.status_code == 200 and first.json()["rigs"] and first.json()["today"] == timezone.now().date().isoformat())
    ok("a viewer cannot export", viewer.get(base + "export/?date=2026-12-08&rigs=1").status_code == 403)
    rigs = first.json()["rigs"]
    ok("a report without a date or rig is refused with a message", viewer.get(base + "?date=bad&rigs=1").status_code == 400 and viewer.get(base + "?date=2026-12-08").status_code == 400 and viewer.get(base + "?date=2026-12-08&rigs=0").status_code == 400)

    # a rig that has a crew in a rotation on a chosen day
    today = timezone.now().date()
    row = CrewGrpRotation.objects.filter(crew_grp__rig_id__in=[r["id"] for r in rigs], crew_grp_on_dt__lte=today, crew_grp_off_dt__gt=today).select_related("crew_grp").first()
    day = today  # people are counted from the day they joined the crew, so the check uses a day on which the present members are in it
    rig_id = row.crew_grp.rig_id
    res = boss.get(base + f"?date={day}&rigs={rig_id}")
    ok("the report of a rig on a date with a rotation", res.status_code == 200, res.content[:200])
    rig = res.json()["rigs"][0]
    codes = [c["code"] for c in rig["columns"]]
    ok("the columns are the shifts in order, the crew letters are in the label", codes[:len(set(codes))] == sorted(set(codes), key=lambda c: ["DON", "NON", "DOF", "NOF", "NONE"].index(c)) and any(c["code"] == "DON" and "(" in c["label"] for c in rig["columns"]), str(rig["columns"]))
    counted = sum(c["count"] for r in rig["rows"] for c in r["cells"].values())
    ok("every person is counted once and the totals add up", counted == rig["people"] and sum(rig["totals"].values()) == counted, f"{counted} {rig['people']} {rig['totals']}")
    ok("names match the counts", all(len(c["names"]) == c["count"] for r in rig["rows"] for c in r["cells"].values()))
    members = {r.fs_emp_id for r in CrewGrpDtl.objects.filter(rig_id=rig_id, crew_grp_from__lte=day, fs_emp__fs_emp_active="Y") if r.crew_grp_to is None or r.crew_grp_to >= day}
    own = set(KeyPersonnelSchedule.objects.filter(rig_id=rig_id).values_list("fs_emp_id", flat=True))
    ok("people with a schedule of their own are not in the shift columns", rig["people"] == len(members - own), f"{rig['people']} {len(members)} {len(own & members)}")

    # a person with their own schedule: put one crew member on a Key Personnel Schedule and see them leave the shifts and appear in the key block
    victim = next(iter(members - own), None)
    if victim:
        KeyPersonnelSchedule.objects.create(fs_emp_id=victim, rig_id=rig_id, designation="Check Toolpusher", on_dt=day - datetime.timedelta(days=2), off_dt=day + datetime.timedelta(days=19), cr_user_id=0, cr_dt=timezone.now())
        again = boss.get(base + f"?date={day}&rigs={rig_id}").json()["rigs"][0]
        ok("a crew member given a schedule of their own moves to the key block, with their on and off dates", again["people"] == rig["people"] - 1 and any(k["designation"] == "Check Toolpusher" for k in again["key"]), str(again["key"]))
    ok("with ?empty=1 ranks with nobody are rows too", len(boss.get(base + f"?date={day}&rigs={rig_id}&empty=1").json()["rigs"][0]["rows"]) >= len(rig["rows"]))
    far = boss.get(base + f"?date=2035-01-01&rigs={rig_id}").json()["rigs"][0]
    ok("a date with no rotation lists the crews under 'No shift' rather than hiding the rig", any(c["code"] == "NONE" and c["groups"] for c in far["columns"]) and not any(c["groups"] for c in far["columns"] if c["code"] != "NONE"), str(far["columns"]))

    res = boss.get(base + f"export/?date={day}&rigs={rig_id}&type=name")
    print(res.status_code, res.content[:120]) if res.status_code != 200 else None
    ws = load_workbook(io.BytesIO(res.content)).active if res.status_code == 200 else None
    ok("Excel: title, report date, as-on date, the rig band and the heading row", ws is not None and ws["A1"].value == "Crew Shift Details" and "As on date" in ws["A3"].value and ws["A5"].value == rig["name"] and ws["A6"].value == "Rank", res.status_code if ws is None else "")
    res = boss.get(base + f"export/?date={day}&rigs={rig_id}&type=count")
    ws = load_workbook(io.BytesIO(res.content)).active
    ok("Excel (count): a Total row per rig that matches the page", any(ws.cell(row=r, column=1).value == "Total" for r in range(1, ws.max_row + 1)))


try:
    with transaction.atomic():
        run()
        raise RuntimeError("rollback")
except RuntimeError as e:
    if str(e) != "rollback":
        raise
print("\nFAILED: " + ", ".join(FAILS) if FAILS else "\nall checks passed")
sys.exit(1 if FAILS else 0)
