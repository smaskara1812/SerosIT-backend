"""Checks Rig Personnel > Crew Group Mapping and Crew Roster (/api/hr/crew-mapping/, /api/hr/crew-roster/): rights, validation, adding several people, one open row
per person, clash with closed rows, close, move (old row closed the day before), the clean-up of people who have left, the roster layout and the Excel download.
One transaction, rolled back.

    cd backend
    .venv/bin/python scripts/check_crew_mapping.py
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

from core.models import MstCrewGrp, MstFsEmployee, MstRig, SysAuditLog, UserPermission, UserProfile
from core.permissions import invalidate_user_access
from hr.models import CrewGrpDtl, CrewGrpRotation

FAILS = []
D = datetime.date


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def person(login, perms, admin=False):
    uid = (UserProfile.objects.order_by("-user_id").first().user_id or 0) + 1
    UserProfile.objects.create(user_id=uid, user_login_id=login, is_app_admin=admin)
    for key, flags in perms.items():
        UserPermission.objects.create(user_id=uid, menu_key=key, can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags, can_delete=False, can_export="export" in flags)
    invalidate_user_access(login)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
    return c


def run():
    base, roster = "/api/hr/crew-mapping/", "/api/hr/crew-roster/"
    today = timezone.now().date()
    rig = MstRig.objects.filter(rig_active="Y").order_by("rig_id").first()
    mk = lambda n: MstCrewGrp.objects.create(rig=rig, crew_grp_name=n, hitch=14, cr_user_id=1, cr_dt=timezone.now())
    ga, gb = mk("ZA"), mk("ZB")
    free = list(MstFsEmployee.objects.filter(fs_emp_active="Y").order_by("pk")[:4])
    CrewGrpDtl.objects.filter(fs_emp__in=free).delete()  # rolled back with everything else
    ok("test data: four active employees with no group", len(free) == 4)
    e1, e2, e3, e4 = free
    long_ago = today - datetime.timedelta(days=40)

    nobody = person("cm_none", {})
    viewer = person("cm_view", {"hr.crew_mapping": ("view",), "hr.crew_roster": ("view",)})
    boss = person("cm_all", {"hr.crew_mapping": ("view", "add", "edit"), "hr.crew_roster": ("view", "export")}, admin=True)  # sees every FS category
    ok("no right, no list", nobody.get(base).status_code == 403 and nobody.get(roster).status_code == 403)
    ok("a viewer can list but not add, move, close or export", viewer.get(base).status_code == 200 and viewer.post(base, {}, format="json").status_code == 403
       and viewer.post(base + "move/", {}, format="json").status_code == 403 and viewer.post(base + "close/", {}, format="json").status_code == 403 and viewer.get(roster + "export/?rig=1").status_code == 403)

    body = {"crew_grp": ga.pk, "from": long_ago.isoformat(), "employees": [e1.pk, e2.pk]}
    ok("a group is required", boss.post(base, {**body, "crew_grp": None}, format="json").status_code == 400)
    ok("employees are required", boss.post(base, {**body, "employees": []}, format="json").status_code == 400)
    ok("a from date is required", boss.post(base, {**body, "from": ""}, format="json").status_code == 400)
    ok("a future from date is refused", boss.post(base, {**body, "from": (today + datetime.timedelta(days=1)).isoformat()}, format="json").status_code == 400)
    ok("a bad date is refused", boss.post(base, {**body, "from": "31/02/2025"}, format="json").status_code == 400)
    r = boss.post(base, body, format="json")
    ok("two people are added in one go", r.status_code == 201 and r.json()["added"] == 2 and CrewGrpDtl.objects.filter(crew_grp=ga, crew_grp_to__isnull=True).count() == 2, r.content[:150])
    ok("the rig comes from the group", CrewGrpDtl.objects.get(fs_emp=e1).rig_id == rig.pk)
    again = boss.post(base, {**body, "employees": [e1.pk, e3.pk]}, format="json")
    ok("someone already in a group is refused and nobody is added", again.status_code == 400 and not CrewGrpDtl.objects.filter(fs_emp=e3).exists(), again.content[:150])
    cands = [x["id"] for x in boss.get(base + "candidates/").json()]
    ok("candidates leave out people who are in a group", e1.pk not in cands)
    rs = boss.post(base + "resolve/", {"text": f"{e1.fs_emp_staff_id}\n{e3.fs_emp_staff_id}, 99999999 junk"}, format="json").json()
    ok("pasted codes: a person in a group is listed as elsewhere", [x["id"] for x in rs["elsewhere"]] == [e1.pk], rs)
    ok("pasted codes: a person in no group is free, an unknown code is reported", [x["id"] for x in rs["free"]] == [e3.pk] and rs["unknown"] == [99999999], rs)

    cl = boss.post(base + "close/", {"ids": [CrewGrpDtl.objects.get(fs_emp=e2).pk], "to": (long_ago - datetime.timedelta(days=1)).isoformat()}, format="json")
    ok("a to date before the from date is refused", cl.status_code == 400)
    ok("a future to date is refused", boss.post(base + "close/", {"ids": [1], "to": (today + datetime.timedelta(days=1)).isoformat()}, format="json").status_code == 400)
    cl = boss.post(base + "close/", {"ids": [CrewGrpDtl.objects.get(fs_emp=e2).pk], "to": (today - datetime.timedelta(days=10)).isoformat()}, format="json")
    ok("a row can be closed", cl.status_code == 200 and CrewGrpDtl.objects.get(fs_emp=e2).crew_grp_to == today - datetime.timedelta(days=10), cl.content[:150])
    clash = boss.post(base, {"crew_grp": gb.pk, "from": (today - datetime.timedelta(days=20)).isoformat(), "employees": [e2.pk]}, format="json")
    ok("adding someone from a date inside an earlier stay is a clash", clash.status_code == 400 and "until" in str(clash.json()), clash.content[:150])
    clash = boss.post(base, {"crew_grp": gb.pk, "from": (today - datetime.timedelta(days=9)).isoformat(), "employees": [e2.pk]}, format="json")
    ok("adding someone from the day after their last stay is fine", clash.status_code == 201, clash.content[:150])
    bad = boss.post(base, {"crew_grp": ga.pk, "from": (today - datetime.timedelta(days=30)).isoformat(), "employees": [e4.pk, e2.pk]}, format="json")
    ok("someone still open elsewhere is refused", bad.status_code == 400)

    mv = boss.post(base + "move/", {"crew_grp": gb.pk, "from": (today - datetime.timedelta(days=5)).isoformat(), "employees": [e1.pk]}, format="json")
    old = CrewGrpDtl.objects.filter(fs_emp=e1, crew_grp=ga).first()
    ok("a move closes the old row the day before and opens the new one", mv.status_code == 200 and old.crew_grp_to == today - datetime.timedelta(days=6) and CrewGrpDtl.objects.filter(fs_emp=e1, crew_grp=gb, crew_grp_to__isnull=True, crew_grp_from=today - datetime.timedelta(days=5)).exists(), mv.content[:150])
    un = boss.post(base + "undo-move/", {"moves": mv.json()["moves"]}, format="json")
    old.refresh_from_db()
    ok("undo puts the old row back and removes the new one", un.status_code == 200 and old.crew_grp_to is None and not CrewGrpDtl.objects.filter(fs_emp=e1, crew_grp=gb).exists(), un.content[:150])
    ok("undoing twice is refused", boss.post(base + "undo-move/", {"moves": mv.json()["moves"]}, format="json").status_code == 400)
    mv = boss.post(base + "move/", {"crew_grp": gb.pk, "from": (today - datetime.timedelta(days=5)).isoformat(), "employees": [e1.pk]}, format="json")
    old = CrewGrpDtl.objects.filter(fs_emp=e1, crew_grp=ga).first()
    ok("moving into the same group is refused", boss.post(base + "move/", {"crew_grp": gb.pk, "from": today.isoformat(), "employees": [e1.pk]}, format="json").status_code == 400)
    ok("moving someone with no group is refused", boss.post(base + "move/", {"crew_grp": gb.pk, "from": today.isoformat(), "employees": [e3.pk]}, format="json").status_code == 400)
    ok("a move date before the person joined is refused", boss.post(base + "move/", {"crew_grp": ga.pk, "from": (today - datetime.timedelta(days=5)).isoformat(), "employees": [e1.pk]}, format="json").status_code == 400)

    l = boss.get(base + f"?crew_grp={gb.pk}").json()
    ok("the list shows open rows of a group", l["count"] == 2 and all(x["to"] is None for x in l["results"]), str(l["count"]))
    ok("the list can show closed rows too", boss.get(base + f"?crew_grp={ga.pk}&state=all").json()["count"] == 2)
    ok("search by name", boss.get(base + f"?q={e1.fs_emp_lname}&crew_grp={gb.pk}").json()["count"] >= 1)

    MstFsEmployee.objects.filter(pk=e1.pk).update(fs_emp_active="N", fs_emp_dol=today - datetime.timedelta(days=2))
    cu = boss.get(base + "cleanup/").json()
    ok("clean-up lists the open row of a leaver", any(x["fs_emp"] == e1.pk and x["left_on"] for x in cu["results"]))
    cc = boss.post(base + "cleanup-close/", {"ids": [x["id"] for x in cu["results"] if x["fs_emp"] == e1.pk]}, format="json")
    ok("clean-up closes it on the leaving date", cc.status_code == 200 and CrewGrpDtl.objects.get(fs_emp=e1, crew_grp=gb).crew_grp_to == today - datetime.timedelta(days=2), cc.content[:150])

    CrewGrpRotation.objects.create(crew_grp=gb, relieving_crew_grp=ga, crew_grp_on_dt=today - datetime.timedelta(days=3), crew_grp_off_dt=today + datetime.timedelta(days=11), cr_user_id=1, cr_dt=timezone.now())
    rl = boss.get(roster).json()
    ok("roster lists rigs with people", any(x["id"] == rig.pk for x in rl["rigs"]))
    rs = boss.get(roster + f"?rig={rig.pk}").json()
    mine = [c for c in rs["crews"] if c["name"] in ("ZA", "ZB")]
    ok("roster has the crew with members", "ZB" in {c["name"] for c in mine}, str([c["name"] for c in rs["crews"]]))
    zb = next(c for c in rs["crews"] if c["name"] == "ZB")
    ok("roster shows the crew's dates and that it is on the rig now", zb["on_rig_now"] and len(zb["dates"]) == 1)
    cells = [s.get(str(zb["id"])) for sec in (rs["crew_positions"], rs["other_positions"]) for p in sec for s in p["slots"]]
    ok("roster shows the person with staff code and name", any(c and c["name"] == str(e2) for c in cells))
    ex = boss.get(roster + f"export/?rig={rig.pk}")
    ok("excel download works", ex.status_code == 200 and ex["Content-Type"].startswith("application/vnd.openxmlformats") and len(ex.content) > 2000)
    ok("export needs a rig", boss.get(roster + "export/").status_code == 400)

    acts = set(SysAuditLog.objects.filter(entity="hr.crew_mapping").values_list("action", flat=True))
    ok("the history log has create and update", {"create", "update"} <= acts, str(acts))


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILS:
        print(f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
        sys.exit(1)
    print("\nAll checks passed.")
