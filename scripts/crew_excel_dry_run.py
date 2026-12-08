"""DRY RUN: compares the crew sheets kept in Excel with what the system holds, and writes a report. It changes NOTHING.

Reads the junior crew sheet of each Excel file given below: the people of each crew (staff code, crew letter A-D) and each crew's ON SIGN / OFF SIGN dates. Compares
them with the open Crew Group Mapping rows and the Crew Group Rotation rows of the matching rig. Writes an Excel report next to the sheets.

    cd backend
    .venv/bin/python scripts/crew_excel_dry_run.py
"""
import datetime
import os
import re
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()
import openpyxl
from django.utils import timezone
from openpyxl.styles import Font, PatternFill

from core.models import MstCrewGrp, MstFsEmployee, MstRig
from hr.models import CrewGrpDtl, CrewGrpRotation

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# file, sheet, rig as named in the system. The EE-05 sheet is the rig the system calls "Axom Rhino" (all 71 people on it are Axom Rhino crew today).
SHEETS = [
    ("EE01 Crew Schedule Updated.xlsx", "Junior Crew Schedule", "EE01"),
    ("CURRENT CREW ROASTER EE-05.xlsx", "JUNIOR CREW", "Axom Rhino"),
]
CREW_COLS = {"A": 3, "B": 6, "C": 9, "D": 12}  # the staff code column of each crew
# System positions that the junior sheets cover (the ranks of the people found on them); anyone else in a crew is key staff.
JUNIOR_RANKS = {"Assistant Driller", "Derrickman", "Floorman", "Roustabout", "Mechanic IC", "Mechanic", "Pump Mechanic", "Electrician", "Senior Electrician", "Assistant Electrician", "Trainee Electrician", "Welder", "Gas Logger"}
TODAY = timezone.now().date()


def norm(s):
    return set(re.findall(r"[a-z]+", (s or "").lower()))


def read_sheet(path, sheet):
    ws = openpyxl.load_workbook(path, data_only=True)[sheet]
    people, dates = [], defaultdict(list)
    date_row = None
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        if any(str(c.value or "").strip().upper() == "ON SIGN" for c in row):
            date_row = row[0].row
            break
    pos = None
    for row in ws.iter_rows(min_row=4, max_row=(date_row or ws.max_row + 1) - 1):
        if row[1].value and str(row[1].value).strip():
            pos = str(row[1].value).strip()
        for crew, col in CREW_COLS.items():
            code, name = row[col - 1].value, row[col].value
            if code and str(code).strip().isdigit():
                people.append({"crew": crew, "position": pos, "staff_id": int(str(code).strip()), "name": str(name or "").strip(), "excel_row": row[0].row})
    for row in ws.iter_rows(min_row=(date_row or 0) + 1, max_row=ws.max_row):
        for crew, col in CREW_COLS.items():
            on, off = row[col - 1].value, row[col].value
            if isinstance(on, datetime.datetime) and isinstance(off, datetime.datetime):
                dates[crew].append((on.date(), off.date()))
    return people, dict(dates)


def run():
    emp_by_staff = {e.fs_emp_staff_id: e for e in MstFsEmployee.objects.filter(fs_emp_staff_id__isnull=False).select_related("rank")}
    open_rows = {r.fs_emp_id: r for r in CrewGrpDtl.objects.filter(crew_grp_to__isnull=True).select_related("rig", "crew_grp")}
    mem, notsheet, keystaff, dates_out, notes = [], [], Counter(), [], []
    totals = Counter()
    for fname, sheet, rig_name in SHEETS:
        rig = MstRig.objects.get(rig_name=rig_name)
        groups = {g.crew_grp_name: g for g in MstCrewGrp.objects.filter(rig=rig)}
        people, dates = read_sheet(os.path.join(ROOT, fname), sheet)
        seen = set()
        for p in people:
            e = emp_by_staff.get(p["staff_id"])
            target = groups.get(p["crew"])
            row = {"file": fname, "rig": rig_name, "crew": p["crew"], "position": p["position"], "staff_id": p["staff_id"], "excel_name": p["name"], "system_name": str(e) if e else "", "system_rank": e.rank.rank_name if e else "",
                   "now_rig": "", "now_crew": "", "action": "", "note": ""}
            if p["staff_id"] in seen:
                row.update(action="REVIEW", note="The same staff code is on the sheet twice.")
            elif not e:
                row.update(action="REVIEW", note="No employee with this staff code in the system.")
            elif e.fs_emp_active != "Y":
                row.update(action="REVIEW", note="The employee is inactive in the system.")
            elif not target:
                row.update(action="REVIEW", note=f"The rig has no crew group {p['crew']}.")
            else:
                cur = open_rows.get(e.pk)
                if cur:
                    row.update(now_rig=cur.rig.rig_name, now_crew=cur.crew_grp.crew_grp_name)
                if not cur:
                    row.update(action="ADD", note="In no crew group now.")
                elif cur.crew_grp_id == target.pk:
                    row.update(action="OK")
                elif cur.rig_id == rig.pk:
                    row.update(action="MOVE", note=f"Move from crew {cur.crew_grp.crew_grp_name} to {p['crew']} (same rig).")
                else:
                    row.update(action="MOVE", note=f"Move from {cur.rig.rig_name} {cur.crew_grp.crew_grp_name} to {rig_name} {p['crew']} (another rig).")
            if e and not (norm(p["name"]) & norm(str(e))):
                row["note"] = (row["note"] + " " if row["note"] else "") + "Name on the sheet differs from the system's: check the staff code."
                if row["action"] in ("OK", "ADD", "MOVE"):
                    row["action"] = row["action"] + "?"
            seen.add(p["staff_id"])
            mem.append(row)
            totals[(rig_name, row["action"])] += 1
        on_sheet = {p["staff_id"] for p in people}
        for g in groups.values():
            if g.crew_grp_name not in CREW_COLS:
                continue
            for r in CrewGrpDtl.objects.filter(crew_grp=g, crew_grp_to__isnull=True, fs_emp__fs_emp_active="Y").select_related("fs_emp__rank"):
                e = r.fs_emp
                if e.fs_emp_staff_id in on_sheet:
                    continue
                if e.rank.rank_name in JUNIOR_RANKS:
                    notsheet.append({"rig": rig_name, "crew": g.crew_grp_name, "staff_id": e.fs_emp_staff_id, "name": str(e), "rank": e.rank.rank_name, "in_group_from": r.crew_grp_from, "note": "A crew position in the system but not on the sheet: close or move."})
                else:
                    keystaff[(rig_name, g.crew_grp_name)] += 1
        # dates
        for crew, g in sorted(groups.items()):
            if crew not in CREW_COLS:
                continue
            ex = dates.get(crew, [])
            sysrows = list(CrewGrpRotation.objects.filter(crew_grp=g, crew_grp_off_dt__gte=ex[0][0] if ex else TODAY).order_by("crew_grp_on_dt"))
            sys_set = {(r.crew_grp_on_dt, r.crew_grp_off_dt) for r in sysrows}
            ex_set = set(ex)
            hitches = Counter((b - a).days for a, b in ex)
            partner = next((c for c, rows in dates.items() if c != crew and ex and rows and rows[0][0] == ex[0][1]), "")
            sys_partner = CrewGrpRotation.objects.filter(crew_grp=g).order_by("-crew_grp_on_dt").values_list("relieving_crew_grp__crew_grp_name", flat=True).first() or ""
            future_sys = sorted(x for x in sys_set if x[1] >= TODAY)
            dates_out.append({
                "rig": rig_name, "crew": crew, "excel_hitch": hitches.most_common(1)[0][0] if hitches else "", "system_hitch": g.hitch,
                "excel_rows": len(ex), "excel_first_on": ex[0][0] if ex else "", "excel_last_off": ex[-1][1] if ex else "",
                "same_rows": len(ex_set & sys_set), "only_excel": len(ex_set - sys_set), "only_system_in_window": len(sys_set - ex_set),
                "system_future_rows": len(future_sys), "system_last_off": future_sys[-1][1] if future_sys else "",
                "excel_pair": partner, "system_pair": sys_partner,
                "action": "OK" if ex_set and ex_set <= sys_set and g.hitch == (hitches.most_common(1)[0][0] if hitches else g.hitch) else "REPLACE dates" if ex else "REVIEW",
            })
            if ex and ex[-1][1] < TODAY + datetime.timedelta(days=60):
                notes.append(f"{rig_name} crew {crew}: the Excel dates end on {ex[-1][1]:%d/%m/%Y}, so they run out (the system may hold later dates).")
    return mem, notsheet, keystaff, dates_out, totals, notes


def main():
    mem, notsheet, keystaff, dates_out, totals, notes = run()
    wb = openpyxl.Workbook()
    head = PatternFill(start_color="1A3F7A", end_color="1A3F7A", fill_type="solid")

    def sheet(title, cols, rows):
        ws = wb.create_sheet(title)
        ws.append(cols)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), head
        for r in rows:
            ws.append([r.get(k, "") for k in cols])
        for i, c in enumerate(cols, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = max(12, min(48, len(c) + 4)) if c != "note" else 70
        ws.freeze_panes = "A2"
        return ws

    wb.remove(wb.active)
    summary = wb.create_sheet("Summary")
    summary.append(["DRY RUN: nothing has been changed", f"as on {TODAY:%d/%m/%Y}"])
    summary["A1"].font = Font(bold=True, size=13)
    summary.append([])
    summary.append(["Rig", "Result", "People"])
    for (rig, act), n in sorted(totals.items()):
        summary.append([rig, act, n])
    summary.append([])
    summary.append(["Key staff (non-junior positions) in crews A-D, left alone:"])
    for (rig, crew), n in sorted(keystaff.items()):
        summary.append([rig, f"crew {crew}", n])
    summary.append([])
    for n in notes:
        summary.append([n])
    summary.column_dimensions["A"].width = 40
    mem.sort(key=lambda r: ({"MOVE": 0, "MOVE?": 1, "ADD": 2, "ADD?": 3, "REVIEW": 4, "OK?": 5, "OK": 6}.get(r["action"], 9), r["rig"], r["crew"]))
    sheet("Membership", ["rig", "crew", "position", "staff_id", "excel_name", "system_name", "system_rank", "now_rig", "now_crew", "action", "note"], mem)
    sheet("In system, not on sheet", ["rig", "crew", "staff_id", "name", "rank", "in_group_from", "note"], notsheet)
    sheet("Dates by crew", ["rig", "crew", "excel_hitch", "system_hitch", "excel_rows", "excel_first_on", "excel_last_off", "same_rows", "only_excel", "only_system_in_window", "system_future_rows", "system_last_off", "excel_pair", "system_pair", "action"], dates_out)
    out = os.path.join(ROOT, f"crew_excel_dry_run_{TODAY:%Y-%m-%d}.xlsx")
    wb.save(out)
    print("Report:", out)
    for (rig, act), n in sorted(totals.items()):
        print(f"  {rig:12} {act:8} {n}")
    print("  not on sheet but junior position in system:", len(notsheet))
    for d in dates_out:
        print(f"  dates {d['rig']} {d['crew']}: excel hitch {d['excel_hitch']} vs system {d['system_hitch']}, same rows {d['same_rows']}, only excel {d['only_excel']}, only system {d['only_system_in_window']}, pair excel {d['excel_pair']} / system {d['system_pair']} -> {d['action']}")
    for n in notes:
        print("  note:", n)


if __name__ == "__main__":
    main()
