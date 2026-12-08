"""Loads the EE01 "Key Personnel Schedule" sheet into Rig Personnel > Key Personnel Schedule. Dry by default: shows what it would load and what it cannot.

Reads: row 4 designation (at the first column of a pair of people), row 5 staff code, row 6 name, row 7 ON SIGN / OFF SIGN, then one on and off date per row.
Skips a person who is not found by staff code, is inactive, or already has dates on the rig that overlap (so it is safe to run twice). The EE-05 "SENIOR CREW" sheet has
names only (no staff codes) in a free layout, so it is not read here.

    cd backend
    .venv/bin/python scripts/key_personnel_import.py            # shows what it would do
    .venv/bin/python scripts/key_personnel_import.py --apply    # loads it
"""
import argparse
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
import openpyxl
from django.db import transaction
from django.utils import timezone

from core import audit as _audit
from core.models import MstFsEmployee, MstRig
from hr.models import KeyPersonnelSchedule

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FILE, SHEET, RIG = "EE01 Crew Schedule Updated.xlsx", "Key Personnel Schedule", "EE01"


def read():
    ws = openpyxl.load_workbook(os.path.join(ROOT, FILE), data_only=True)[SHEET]
    people, title = [], ""
    for col in range(1, ws.max_column + 1):
        if str(ws.cell(7, col).value or "").strip().upper() != "ON SIGN":
            continue
        title = str(ws.cell(4, col).value or "").strip() or title
        code = ws.cell(5, col).value
        rows = []
        for r in range(8, ws.max_row + 1):
            on, off = ws.cell(r, col).value, ws.cell(r, col + 1).value
            if isinstance(on, datetime.datetime) and isinstance(off, datetime.datetime):
                rows.append((on.date(), off.date()))
        people.append({"designation": title.title(), "code": int(str(code).strip()) if code and str(code).strip().isdigit() else None, "name": str(ws.cell(6, col).value or "").strip(), "rows": rows})
    return people


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()
    rig = MstRig.objects.get(rig_name=RIG)
    todo, skipped = [], []
    for p in read():
        e = MstFsEmployee.objects.filter(fs_emp_staff_id=p["code"]).first() if p["code"] else None
        if not p["rows"]:
            skipped.append((p, "no dates on the sheet"))
        elif not e:
            skipped.append((p, "staff code not found in the system"))
        elif e.fs_emp_active != "Y":
            skipped.append((p, "inactive in the system"))
        elif KeyPersonnelSchedule.objects.filter(fs_emp=e, rig=rig, on_dt__lt=p["rows"][-1][1], off_dt__gt=p["rows"][0][0]).exists():
            skipped.append((p, "already has dates on this rig"))
        else:
            todo.append((p, e))
    for p, e in todo:
        print(f"  load  {p['designation']:24} {p['code']} {p['name']:24} {len(p['rows'])} rows {p['rows'][0][0]:%d/%m/%Y} to {p['rows'][-1][1]:%d/%m/%Y}  (system: {e})")
    for p, why in skipped:
        print(f"  SKIP  {p['designation']:24} {p['code']} {p['name']:24} {why}")
    print(f"{len(todo)} people to load ({sum(len(p['rows']) for p, _ in todo)} rows), {len(skipped)} skipped.")
    if not a.apply:
        print("Dry: nothing changed. Run again with --apply.")
        return
    from types import SimpleNamespace
    from django.contrib.auth import get_user_model

    user = get_user_model().objects.filter(is_superuser=True).order_by("pk").first()
    request = SimpleNamespace(user=user, META={}, data={}, method="POST", path="/scripts/key_personnel_import")
    uid, _n = _audit.current_user(request)
    now, made = timezone.now(), []
    with transaction.atomic():
        for p, e in todo:
            for on, off in p["rows"]:
                made.append(KeyPersonnelSchedule.objects.create(fs_emp=e, rig=rig, designation=p["designation"][:60], on_dt=on, off_dt=off, cr_user_id=uid or 1, cr_dt=now))
    for r in made:
        r = KeyPersonnelSchedule.objects.select_related("fs_emp", "rig").get(pk=r.pk)
        _audit.record_action(request, "create", "hr.key_personnel", r.pk, f"{r.fs_emp} · {r.rig.rig_name} · {r.designation}", {k: {"old": None, "new": v} for k, v in _audit.snapshot(r).items() if v not in (None, "")}, target=r)
    print(f"Loaded {len(made)} rows.")


if __name__ == "__main__":
    main()
