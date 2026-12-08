"""Checks Rig Personnel > Crew Group Rotation (/api/hr/crew-rotations/): the date maths (odd hitch split), rights, validation, the paired save, overlap refusal,
the pairing rule, the next-date helper, the list filters, delete-from-date and the history log. Everything runs in one transaction that is rolled back.

    cd backend
    .venv/bin/python scripts/check_crew_rotation.py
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

from core.models import MstCrewGrp, MstRig, SysAuditLog, UserPermission, UserProfile
from core.permissions import invalidate_user_access
from hr import crew_rotation as cr
from hr.models import CrewGrpRotation

FAILS = []
D = datetime.date


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def person(login, flags):
    uid = (UserProfile.objects.order_by("-user_id").first().user_id or 0) + 1
    UserProfile.objects.create(user_id=uid, user_login_id=login, is_app_admin=False)
    if flags:
        UserPermission.objects.create(user_id=uid, menu_key="hr.crew_rotation", can_view="view" in flags, can_add="add" in flags, can_edit=False, can_delete="delete" in flags, can_export=False)
    invalidate_user_access(login)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
    return c


def run():
    # --- the maths, as in the legacy screenshot: hitch 21, first change 02/03/2027
    g, r = cr.pair_schedules(D(2027, 3, 2), 21, 3)
    ok("group dates", g[0] == (D(2027, 3, 2), D(2027, 3, 23)) and g[1] == (D(2027, 4, 13), D(2027, 5, 4)) and g[2] == (D(2027, 5, 25), D(2027, 6, 15)), str(g))
    ok("relieving dates", r[0] == (D(2027, 3, 23), D(2027, 4, 13)) and r[2] == (D(2027, 6, 15), D(2027, 7, 6)), str(r))
    s = cr.shifts(D(2027, 3, 2), D(2027, 3, 23))
    ok("odd hitch split 11 + 10 on and off", s == [(D(2027, 3, 2), D(2027, 3, 12), "DON"), (D(2027, 3, 13), D(2027, 3, 22), "NON"), (D(2027, 3, 23), D(2027, 4, 2), "DOF"), (D(2027, 4, 3), D(2027, 4, 12), "NOF")], str(s))
    s28 = cr.shifts(D(2023, 4, 21), D(2023, 5, 19))
    ok("even hitch 14 + 14 matches legacy data", s28[0] == (D(2023, 4, 21), D(2023, 5, 4), "DON") and s28[3] == (D(2023, 6, 2), D(2023, 6, 15), "NOF"), str(s28))

    base = "/api/hr/crew-rotations/"
    rig = MstRig.objects.filter(rig_active="Y").order_by("rig_id").first()
    other = MstRig.objects.filter(rig_active="Y").exclude(pk=rig.pk).order_by("rig_id").first()
    mk = lambda rg, n, h: MstCrewGrp.objects.create(rig=rg, crew_grp_name=n, hitch=h, cr_user_id=1, cr_dt=timezone.now())
    a, b, c3, odd, foreign = mk(rig, "ZA", 21), mk(rig, "ZB", 21), mk(rig, "ZC", 21), mk(rig, "ZD", 28), mk(other, "ZE", 21)

    nobody, viewer, boss = person("cr_none", None), person("cr_view", ("view",)), person("cr_all", ("view", "add", "delete"))
    ok("no right, no list", nobody.get(base).status_code == 403)
    ok("a viewer can list", viewer.get(base).status_code == 200)
    ok("a viewer cannot preview", viewer.post(base + "preview/", {}, format="json").status_code == 403)
    ok("a viewer cannot save", viewer.post(base, {}, format="json").status_code == 403)
    ok("a viewer cannot delete", viewer.post(base + "remove-from/", {}, format="json").status_code == 403)

    body = {"crew_grp": a.pk, "relieving_crew_grp": b.pk, "on": "2031-03-02", "rotations": 3}
    for k, label in (("crew_grp", "group"), ("relieving_crew_grp", "relieving group"), ("on", "date"), ("rotations", "rotations")):
        bad = {x: v for x, v in body.items() if x != k}
        ok(f"{label} is required", boss.post(base + "preview/", bad, format="json").status_code == 400)
    for n in (0, 61, "x"):
        ok(f"{n} rotations refused", boss.post(base + "preview/", {**body, "rotations": n}, format="json").status_code == 400)
    ok("same group as reliever refused", boss.post(base + "preview/", {**body, "relieving_crew_grp": a.pk}, format="json").status_code == 400)
    ok("reliever of another rig refused", boss.post(base + "preview/", {**body, "relieving_crew_grp": foreign.pk}, format="json").status_code == 400)
    ok("different hitch refused", boss.post(base + "preview/", {**body, "relieving_crew_grp": odd.pk}, format="json").status_code == 400)
    ok("a bad date is refused", boss.post(base + "preview/", {**body, "on": "31/02/2031"}, format="json").status_code == 400)

    p = boss.post(base + "preview/", body, format="json")
    j = p.json()
    ok("preview works and saves nothing", p.status_code == 200 and len(j["group"]["rotations"]) == 3 and not CrewGrpRotation.objects.filter(crew_grp=a).exists(), p.content[:150])
    ok("preview carries the shifts", len(j["group"]["rotations"][0]["shifts"]) == 4)
    ok("a past first date only warns", boss.post(base + "preview/", {**body, "on": "2020-01-01"}, format="json").json().get("warnings"))

    s = boss.post(base, body, format="json")
    ok("save makes rows for both groups", s.status_code == 201 and s.json()["created"] == 6 and CrewGrpRotation.objects.filter(crew_grp__in=[a, b]).count() == 6, s.content[:150])
    row = CrewGrpRotation.objects.filter(crew_grp=b).order_by("crew_grp_on_dt").first()
    ok("the relieving group starts the day the group comes off and names the group", row.crew_grp_on_dt == D(2031, 3, 23) and row.relieving_crew_grp_id == a.pk)
    ok("created date is now", row.cr_dt.date() == timezone.now().date())
    ok("saving the same schedule again is refused as an overlap", boss.post(base, body, format="json").status_code == 400 and CrewGrpRotation.objects.filter(crew_grp__in=[a, b]).count() == 6)
    ok("a group paired with another group is refused", boss.post(base + "preview/", {**body, "relieving_crew_grp": c3.pk, "on": "2033-01-01"}, format="json").status_code == 400)
    ok("the reliever paired with another group is refused", boss.post(base + "preview/", {"crew_grp": c3.pk, "relieving_crew_grp": b.pk, "on": "2033-01-01", "rotations": 1}, format="json").status_code == 400)

    n = boss.get(base + f"next-date/?crew_grp={a.pk}").json()
    ok("next date is last off + hitch and carries the pair", n["next_on"] == "2031-07-06" and n["relieving_crew_grp"] == b.pk, str(n))
    ok("no rows, no next date", boss.get(base + f"next-date/?crew_grp={c3.pk}").json()["next_on"] is None)
    more = boss.post(base, {**body, "on": n["next_on"], "rotations": 1}, format="json")
    ok("the schedule continues from the next date", more.status_code == 201, more.content[:150])

    l = boss.get(base + f"?rig={rig.pk}&crew_grp={a.pk}").json()
    ok("list filters by group; every row has shifts", l["count"] == 4 and all(len(x["shifts"]) == 4 for x in l["results"]), str(l["count"]))
    ok("date range filter", boss.get(base + f"?crew_grp={a.pk}&date_from=2031-03-01&date_to=2031-03-10").json()["count"] == 1)
    ok("options list the groups", any(g_["name"] == "ZA" for r_ in boss.get(base + "options/").json()["rigs"] for g_ in r_["groups"]))

    pv = boss.post(base + "remove-preview/", {"crew_grp": a.pk, "from": "2031-05-01"}, format="json").json()
    ok("remove preview counts both groups' rows", pv["count"] > 0 and set(pv["groups"]) == {"ZA", "ZB"}, str(pv))
    ok("remove preview deleted nothing", CrewGrpRotation.objects.filter(crew_grp__in=[a, b]).count() == 8)
    dl = boss.post(base + "remove-from/", {"crew_grp": a.pk, "from": "2031-05-01"}, format="json")
    left = CrewGrpRotation.objects.filter(crew_grp__in=[a, b])
    ok("delete from a date removes the pair's later rows only", dl.status_code == 200 and left.count() == 8 - dl.json()["deleted"] and 0 < left.count() < 8 and all(x.crew_grp_off_dt < D(2031, 5, 1) for x in left), dl.content[:150])
    ok("rows ending before the date stay", CrewGrpRotation.objects.filter(crew_grp=a, crew_grp_on_dt=D(2031, 3, 2)).exists())
    ok("nothing to delete is refused", boss.post(base + "remove-from/", {"crew_grp": a.pk, "from": "2040-01-01"}, format="json").status_code == 400)

    pr = boss.get(base + "pairs/").json()
    mine = [x for x in pr["pairs"] if {g_["name"] for g_ in x["groups"]} == {"ZA", "ZB"} and x["rig"] == rig.pk]
    ok("pairs lists the pair once with its end date", len(mine) == 1 and mine[0]["planned_until"] == "2031-04-13", str(mine))
    ok("a pair planned far ahead has nobody on the rig today and the next group named", mine[0]["on_now"] is None and mine[0]["next"]["group"] == "ZA")
    t = timezone.now().date()
    e = mk(rig, "ZF", 21)
    boss.post(base, {"crew_grp": c3.pk, "relieving_crew_grp": e.pk, "on": (t - datetime.timedelta(days=5)).isoformat(), "rotations": 1}, format="json")
    live = [x for x in boss.get(base + "pairs/").json()["pairs"] if {g_["name"] for g_ in x["groups"]} == {"ZC", "ZF"} and x["rig"] == rig.pk]
    ok("pairs shows who is on the rig today", len(live) == 1 and live[0]["on_now"]["group"] == "ZC" and live[0]["on_now"]["until"] == (t + datetime.timedelta(days=16)).isoformat(), str(live))
    ok("pairs shows the next group and the days to it", live[0]["next"]["group"] == "ZF" and live[0]["next"]["days"] == 16, str(live))
    ok("dates ending within 60 days are flagged soon", live[0]["state"] == "soon", str(live))
    ok("a viewer can see the pairs", viewer.get(base + "pairs/").status_code == 200 and nobody.get(base + "pairs/").status_code == 403)
    acts = set(SysAuditLog.objects.filter(entity="hr.crew_rotation").values_list("action", flat=True))
    ok("the history log has the creates and the deletes", {"create", "delete"} <= acts, str(acts))


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILS:
        print(f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
        sys.exit(1)
    print("\nAll checks passed.")
