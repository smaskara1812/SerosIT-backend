"""Checks Rig Personnel > Key Personnel Schedule (/api/hr/key-personnel/): rights, validation, planning one person and a relieved pair, the alternation, overlap
refusal, the status list (on now, next on, running out), delete from a date, the history log. One transaction, rolled back.

    cd backend
    .venv/bin/python scripts/check_key_personnel.py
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

from core.models import MstFsEmployee, MstRig, SysAuditLog, UserPermission, UserProfile
from core.permissions import invalidate_user_access
from hr.models import KeyPersonnelSchedule
from hr.views.key_personnel import schedule

FAILS = []
T = datetime.timedelta


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def person(login, perms, admin=False):
    uid = (UserProfile.objects.order_by("-user_id").first().user_id or 0) + 1
    UserProfile.objects.create(user_id=uid, user_login_id=login, is_app_admin=admin)
    for key, flags in perms.items():
        UserPermission.objects.create(user_id=uid, menu_key=key, can_view="view" in flags, can_add="add" in flags, can_edit=False, can_delete="delete" in flags, can_export=False)
    invalidate_user_access(login)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
    return c


def run():
    base = "/api/hr/key-personnel/"
    today = timezone.now().date()
    rig = MstRig.objects.filter(rig_active="Y").order_by("rig_id").first()
    a, b = list(MstFsEmployee.objects.filter(fs_emp_active="Y").order_by("pk")[:2])

    rows = schedule(datetime.date(2026, 11, 10), 21, 3)
    ok("a schedule alternates on and off a hitch apart", rows[0] == (datetime.date(2026, 11, 10), datetime.date(2026, 12, 1)) and rows[1][0] == datetime.date(2026, 12, 22), str(rows))
    ok("the relief starts one hitch later", schedule(datetime.date(2026, 11, 10), 21, 1, 1)[0] == (datetime.date(2026, 12, 1), datetime.date(2026, 12, 22)))

    nobody = person("kp_none", {})
    viewer = person("kp_view", {"hr.key_personnel": ("view",)})
    boss = person("kp_boss", {}, admin=True)
    ok("no right, no page", nobody.get(base + "options/").status_code == 403)
    ok("a viewer sees the rigs", viewer.get(base).status_code == 200 and viewer.get(base).json()["rigs"])
    pp = boss.get(base + f"people/?rig={rig.pk}&rig_only=1&key_only=1").json()
    ok("the picker lists key people of the rig, a page at a time", "results" in pp and all(x["rank_name"] not in ("Roustabout", "Floorman", "Derrickman") for x in pp["results"]), str(pp)[:200])
    allp = boss.get(base + "people/?rig_only=0&key_only=0").json()
    nxt = boss.get(base + f"people/?rig_only=0&key_only=0&offset={len(allp['results'])}").json()
    ok("each person shows the rig they are assigned to now (or none)", all({"group_rig", "group", "key_rigs"} <= set(x) for x in allp["results"]))
    ok("scrolling asks for the next page without repeats", allp["more"] and nxt["results"] and not {x["id"] for x in allp["results"]} & {x["id"] for x in nxt["results"]})
    ok("a viewer cannot add", viewer.post(base, {}, format="json").status_code == 403 and viewer.post(base + "remove-from/", {}, format="json").status_code == 403)

    start = today - T(days=10)
    body = {"rig": rig.pk, "fs_emp": a.pk, "designation": "Toolpusher", "first_on": start.isoformat(), "hitch": 21, "count": 3}
    ok("a bad hitch is refused", boss.post(base, {**body, "hitch": 0}, format="json").status_code == 400 and boss.post(base, {**body, "hitch": 500}, format="json").status_code == 400)
    ok("too many rotations are refused", boss.post(base, {**body, "count": 99}, format="json").status_code == 400)
    ok("a missing designation is refused", boss.post(base, {**body, "designation": ""}, format="json").status_code == 400)
    ok("a bad date is refused", boss.post(base, {**body, "first_on": "31/02/2026"}, format="json").status_code == 400)
    ok("the relief cannot be the same person", boss.post(base, {**body, "relief": {"fs_emp": a.pk, "designation": "Toolpusher"}}, format="json").status_code == 400)
    pv = boss.post(base + "preview/", {**body, "relief": {"fs_emp": b.pk, "designation": "Toolpusher"}}, format="json").json()
    ok("preview shows both people and changes nothing", len(pv["plan"]) == 2 and not KeyPersonnelSchedule.objects.filter(rig=rig, fs_emp__in=[a, b]).exists(), str(pv)[:200])

    r = boss.post(base, {**body, "relief": {"fs_emp": b.pk, "designation": "Toolpusher"}}, format="json")
    ok("a relieved pair is saved in one go", r.status_code == 201 and r.json()["added"] == 6, r.content[:150])
    ra, rb = KeyPersonnelSchedule.objects.filter(fs_emp=a, rig=rig).order_by("on_dt").first(), KeyPersonnelSchedule.objects.filter(fs_emp=b, rig=rig).order_by("on_dt").first()
    ok("the relief goes on when the first person goes off", rb.on_dt == ra.off_dt)
    ok("planning over existing dates is refused", boss.post(base, {**body, "first_on": (start + T(days=5)).isoformat()}, format="json").status_code == 400)

    lst = boss.get(base + f"?rig={rig.pk}").json()
    pa = next(p for p in lst["people"] if p["fs_emp"] == a.pk)
    pb = next(p for p in lst["people"] if p["fs_emp"] == b.pk)
    ok("the person on the rig now is shown as on", pa["on_now"] and pa["on_until"] == (start + T(days=21)).isoformat() and not pb["on_now"], str(pa))
    ok("the relief shows the next on date", pb["next_on"] == (start + T(days=21)).isoformat(), str(pb))
    ok("dates running past the horizon are not flagged", not pa["running_out"])
    ok("rows of one person are listed", len(boss.get(base + f"rows/?rig={rig.pk}&fs_emp={a.pk}").json()) == 3)

    pre = boss.post(base + "remove-preview/", {"rig": rig.pk, "fs_emp": a.pk, "from": (start + T(days=40)).isoformat()}, format="json").json()
    ok("remove preview counts the rows", pre["count"] == 2, str(pre))
    rm = boss.post(base + "remove-from/", {"rig": rig.pk, "fs_emp": a.pk, "from": (start + T(days=40)).isoformat()}, format="json")
    ok("remove-from deletes the rows that end on or after the date", rm.status_code == 200 and KeyPersonnelSchedule.objects.filter(fs_emp=a, rig=rig).count() == 1 and KeyPersonnelSchedule.objects.filter(fs_emp=b, rig=rig).count() == 3)
    ok("deleting nothing is refused", boss.post(base + "remove-from/", {"rig": rig.pk, "fs_emp": a.pk, "from": (start + T(days=400)).isoformat()}, format="json").status_code == 400)
    short = boss.get(base + f"?rig={rig.pk}").json()["people"]
    ok("a person whose dates end soon is flagged", next(p for p in short if p["fs_emp"] == a.pk)["running_out"])

    acts = set(SysAuditLog.objects.filter(entity="hr.key_personnel").values_list("action", flat=True))
    ok("the history log has create and delete", {"create", "delete"} <= acts, str(acts))


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILS:
        print(f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
        sys.exit(1)
    print("\nAll checks passed.")
