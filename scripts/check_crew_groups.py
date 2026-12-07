"""Checks Masters > HR > Rig Crew Groups (/api/masters/crew-groups/): rights, validation, the unique rig + name, the locked name and rig, the hitch rule, the
member count, no delete, the history log and the rig filter. Everything runs in one transaction that is rolled back.

    cd backend
    .venv/bin/python scripts/check_crew_groups.py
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

from core.models import MstCrewGrp, MstFsEmployee, MstRig, UserPermission, UserProfile
from core.permissions import invalidate_user_access
from hr.models import CrewGrpDtl

FAILS = []


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def person(login, flags):
    uid = (UserProfile.objects.order_by("-user_id").first().user_id or 0) + 1
    UserProfile.objects.create(user_id=uid, user_login_id=login, is_app_admin=False)
    if flags:
        UserPermission.objects.create(user_id=uid, menu_key="masters.crew_groups", can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags,
                                      can_delete="delete" in flags, can_export=False)
    invalidate_user_access(login)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
    return c


def run():
    base = "/api/masters/crew-groups/"
    rig = MstRig.objects.filter(rig_active="Y").order_by("rig_id").first()
    other = MstRig.objects.filter(rig_active="Y").exclude(pk=rig.pk).order_by("rig_id").first()
    nobody = person("cg_none", None)
    viewer = person("cg_view", ("view",))
    editor = person("cg_edit", ("view", "add", "edit", "delete"))

    ok("no right, no list", nobody.get(base).status_code == 403)
    ok("a viewer can list", viewer.get(base).status_code == 200)
    ok("a viewer cannot add", viewer.post(base, {"rig": rig.pk, "crew_grp_name": "ZQ", "hitch": 21}, format="json").status_code == 403)

    r = editor.post(base, {"rig": rig.pk, "crew_grp_name": " zq ", "hitch": 21}, format="json")
    ok("a group can be added; the name is tidied to capitals", r.status_code == 201 and r.json()["crew_grp_name"] == "ZQ", r.content[:150])
    gid = r.json()["crew_grp_id"]
    ok("the created date is set to now", MstCrewGrp.objects.get(pk=gid).cr_dt.date() == timezone.now().date())
    d = editor.post(base, {"rig": rig.pk, "crew_grp_name": "zq", "hitch": 28}, format="json")
    ok("the same name on the same rig is refused with the rig named", d.status_code == 400 and rig.rig_name in str(d.json()), d.content[:150])
    ok("the same name on another rig is fine", editor.post(base, {"rig": other.pk, "crew_grp_name": "ZQ", "hitch": 21}, format="json").status_code == 201)
    for bad in ("", "ABCD", "A-1", "A B"):
        ok(f"name '{bad}' is refused", editor.post(base, {"rig": rig.pk, "crew_grp_name": bad, "hitch": 21}, format="json").status_code == 400)
    for bad in (0, -1, 100, 2.5, None):
        ok(f"hitch {bad} is refused", editor.post(base, {"rig": rig.pk, "crew_grp_name": "ZR", "hitch": bad}, format="json").status_code == 400)
    ok("the rig is required", editor.post(base, {"crew_grp_name": "ZR", "hitch": 21}, format="json").status_code == 400)

    ok("the name cannot be changed", editor.patch(f"{base}{gid}/", {"crew_grp_name": "ZW"}, format="json").status_code == 400)
    ok("the rig cannot be changed", editor.patch(f"{base}{gid}/", {"rig": other.pk}, format="json").status_code == 400)
    ok("the same name and rig sent back is accepted", editor.patch(f"{base}{gid}/", {"crew_grp_name": "zq", "rig": rig.pk, "hitch": 28}, format="json").status_code == 200)
    ok("the hitch can change", MstCrewGrp.objects.get(pk=gid).hitch == 28)

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y").first()
    today = timezone.now().date()
    CrewGrpDtl.objects.create(fs_emp=emp, rig=rig, crew_grp_id=gid, crew_grp_from=today - datetime.timedelta(days=5), cr_user_id=1, cr_dt=timezone.now())
    CrewGrpDtl.objects.create(fs_emp=emp, rig=rig, crew_grp_id=gid, crew_grp_from=today - datetime.timedelta(days=90), crew_grp_to=today - datetime.timedelta(days=6), cr_user_id=1, cr_dt=timezone.now())
    row = next(x for x in viewer.get(base + f"?rig={rig.pk}&page_size=500").json().get("results", viewer.get(base + f"?rig={rig.pk}&page_size=500").json()) if x["crew_grp_id"] == gid)
    ok("the member count is today's members only", row["member_count"] == 1, str(row["member_count"]))
    listed = viewer.get(base + f"?rig={other.pk}&page_size=500").json()
    listed = listed.get("results", listed)
    ok("the rig filter shows only that rig", all(x["rig"] == other.pk for x in listed) and listed)

    ok("delete is refused even with the Delete right", editor.delete(f"{base}{gid}/").status_code == 400 and MstCrewGrp.objects.filter(pk=gid).exists())

    from core.models import SysAuditLog

    acts = set(SysAuditLog.objects.filter(entity="masters.crew_groups", record_id=str(gid)).values_list("action", flat=True))
    ok("the history log has the create and the update", {"create", "update"} <= acts, str(acts))
    ok("the real data has no duplicate rig and name", not any(MstCrewGrp.objects.filter(rig=g.rig, crew_grp_name=g.crew_grp_name).count() > 1 for g in MstCrewGrp.objects.all()[:200]))


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILS:
        print(f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
        sys.exit(1)
    print("\nAll checks passed.")
