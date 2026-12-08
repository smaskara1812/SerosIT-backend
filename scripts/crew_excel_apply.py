"""APPLY step for the Excel crew correction: moves people into the crew group their Excel sheet puts them in.

Uses the same matching as crew_excel_dry_run.py and acts only on rows it marks plain MOVE (the name on the sheet matches the system). It never touches REVIEW rows,
rows whose name differs ("MOVE?"), people missing from the sheet, key staff, or any rotation dates.

Each move closes the open row the day before the move date and opens a new row, as the Crew Group Mapping page's Move does, and writes audit entries.
A CSV of the rows it closed is saved next to the sheets first (the way back).

    cd backend
    .venv/bin/python scripts/crew_excel_apply.py                 # shows what it would do, changes nothing
    .venv/bin/python scripts/crew_excel_apply.py --apply         # does it
    .venv/bin/python scripts/crew_excel_apply.py --apply --user boss --from 2026-12-08
"""
import argparse
import csv
import datetime
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from core import audit as _audit
from core.models import MstCrewGrp, MstFsEmployee, MstRig
from hr.models import CrewGrpDtl
from scripts.crew_excel_dry_run import ROOT, run
from hr.views.crew_mapping import _created, _updated


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--user", default=None, help="login the audit entries are written as (default: the first superuser)")
    ap.add_argument("--from", dest="start", default=None, help="move date, YYYY-MM-DD (default: today)")
    a = ap.parse_args()
    today = timezone.now().date()
    start = datetime.date.fromisoformat(a.start) if a.start else today
    if start > today:
        sys.exit("The move date cannot be in the future.")
    User = get_user_model()
    user = User.objects.filter(username=a.user).first() if a.user else User.objects.filter(is_superuser=True).order_by("pk").first()
    if not user:
        sys.exit("No user found for the audit entries; pass --user.")
    request = SimpleNamespace(user=user, META={}, data={}, method="POST", path="/scripts/crew_excel_apply")
    uid, _n = _audit.current_user(request)

    mem = run()[0]
    todo = [m for m in mem if m["action"] == "MOVE"]
    skipped = [m for m in mem if m["action"] not in ("MOVE", "OK")]
    plan, problems = [], []
    for m in todo:
        e = MstFsEmployee.objects.get(fs_emp_staff_id=m["staff_id"])
        old = CrewGrpDtl.objects.filter(fs_emp=e, crew_grp_to__isnull=True).select_related("rig", "crew_grp").first()
        group = MstCrewGrp.objects.get(rig=MstRig.objects.get(rig_name=m["rig"]), crew_grp_name=m["crew"])
        if not old or old.crew_grp_id == group.pk:
            problems.append(f"{m['staff_id']} {m['system_name']}: nothing to move any more")
        elif old.crew_grp_from > start - datetime.timedelta(days=1):
            problems.append(f"{m['staff_id']} {m['system_name']}: joined {old.crew_grp.crew_grp_name} on {old.crew_grp_from}, so cannot move on {start}")
        else:
            plan.append((e, old, group))
    print(f"Move date {start:%d/%m/%Y}. To move: {len(plan)}. Not moved (need a look): {len(problems)}. Left alone (review, name differs, add, or not plain): {len(skipped)}.")
    for p in problems:
        print("  skip:", p)
    for s in skipped:
        print(f"  left: {s['action']:7} {s['rig']} {s['crew']} {s['staff_id']} {s['excel_name']} | {s['note']}")
    if not a.apply:
        print("Dry: nothing changed. Run again with --apply.")
        return
    backup = os.path.join(ROOT, f"crew_excel_apply_backup_{timezone.now():%Y-%m-%d_%H%M%S}.csv")
    with open(backup, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["crew_grp_dtl_id", "fs_emp_id", "rig_id", "crew_grp_id", "crew_grp_from", "crew_grp_to_before_was_empty"])
        for e, old, g in plan:
            w.writerow([old.crew_grp_dtl_id, e.pk, old.rig_id, old.crew_grp_id, old.crew_grp_from, "yes"])
    now = timezone.now()
    made = []
    with transaction.atomic():
        for e, old, group in plan:
            before = _audit.snapshot(old)
            old.crew_grp_to, old.mod_user_id, old.mod_dt = start - datetime.timedelta(days=1), uid, now
            old.save(update_fields=["crew_grp_to", "mod_user_id", "mod_dt"])
            made.append((old, before, CrewGrpDtl.objects.create(fs_emp=e, rig=group.rig, crew_grp=group, crew_grp_from=start, cr_user_id=uid or 1, cr_dt=now)))
    for old, before, new in made:
        _updated(request, old, before)
        _created(request, new)
    print(f"Moved {len(made)} people. Backup of the closed rows: {backup}")


if __name__ == "__main__":
    main()
