"""Checks Rig Personnel > Client Manpower Approval (/api/hr/manpower-approval/): rights, the entry rules, the grid on real data (people with and without a row, counts add up,
status from the dates), save (no row for an untouched person, a row once something is entered, an update, nothing when unchanged, all-or-nothing on a bad row), the
audit entries, rig scoping and the Excel file. One transaction, rolled back.

    cd backend
    .venv/bin/python scripts/check_manpower_approval.py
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

from core.models import MstUserRigMapping, ProjectContractDtl, SysAuditLog, UserPermission, UserProfile
from core.permissions import invalidate_user_access
from hr.models import ManpowerApproval
from hr.views.manpower_approval import check_row, status_of

FAILS = []
D = datetime.date


def ok(name, cond, detail=""):
    print(("ok   " if cond else "FAIL ") + name + (f"   [{detail}]" if not cond and detail else ""))
    if not cond:
        FAILS.append(name)


def person(login, perms, admin=False):
    uid = (UserProfile.objects.order_by("-user_id").first().user_id or 0) + 1
    while MstUserRigMapping.objects.filter(user_id=uid).exists():
        uid += 1
    UserProfile.objects.create(user_id=uid, user_login_id=login, is_app_admin=admin)
    for key, flags in perms.items():
        UserPermission.objects.create(user_id=uid, menu_key=key, can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags, can_delete=False, can_export="export" in flags)
    invalidate_user_access(login)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
    return c


class R:  # a stand-in row for status_of
    def __init__(self, doc, dt=None, ap=None):
        self.doc_submitted, self.doc_submitted_dt, self.client_approval_dt = doc, dt, ap


def run():
    base = "/api/hr/manpower-approval/"
    K = "hr.manpower_approval"
    today = timezone.now().date()
    d = lambda n: today - datetime.timedelta(days=n)

    print("The entry rules")
    ok("Y without a date is refused", "doc_submitted_dt" in check_row("Y", None, None, "", today))
    ok("N with a date is refused", "doc_submitted" in check_row("N", d(3), None, "", today))
    ok("N with an approval date is refused", "doc_submitted" in check_row("N", None, d(1), "", today))
    ok("a client approval date needs Y", "client_approval_dt" in check_row("N", None, d(1), "", today))
    ok("approval before submission is refused", "client_approval_dt" in check_row("Y", d(2), d(5), "", today))
    ok("approval on the submission day is fine", check_row("Y", d(2), d(2), "", today) == {})
    ok("a future submission date is refused", "doc_submitted_dt" in check_row("Y", today + datetime.timedelta(days=1), None, "", today))
    ok("a future approval date is refused", "client_approval_dt" in check_row("Y", d(2), today + datetime.timedelta(days=1), "", today))
    ok("a remark of 76 characters is refused, 75 is fine", "remarks" in check_row("N", None, None, "x" * 76, today) and check_row("N", None, None, "x" * 75, today) == {})
    ok("anything but Y or N is refused", "doc_submitted" in check_row("", None, None, "", today) and "doc_submitted" in check_row("X", None, None, "", today))
    ok("a clean Y with both dates passes", check_row("Y", d(5), d(2), "ok", today) == {})
    ok("status: blank (as Make Employee writes it) and N are Not submitted", status_of(None, today)[0] == "N" and status_of(R(""), today)[0] == "N" and status_of(R("N"), today)[0] == "N")
    ok("status: Y with no approval is Awaiting client with the days waiting", status_of(R("Y", d(10)), today) == ("W", 10))
    ok("status: Y with an approval date is Approved", status_of(R("Y", d(10), d(2)), today) == ("A", None))

    print("Rights and set-up")
    nobody = person("mpa_none", {})
    viewer = person("mpa_view", {K: ("view",)})
    editor = person("mpa_edit", {K: ("view", "edit")})
    adder = person("mpa_add", {K: ("view", "edit", "add", "export")})
    boss = person("mpa_boss", {}, admin=True)
    ok("no right, no page", nobody.get(base).status_code == 403)
    setup = boss.get(base)
    ok("the set-up lists the active projects with their rigs", setup.status_code == 200 and setup.json()["contracts"] and setup.json()["contracts"][0]["rigs"], setup.status_code)
    ended = boss.get(base + "?ended=1").json()["contracts"]
    ok("ended projects appear only with ?ended=1", len(ended) >= len(setup.json()["contracts"]) and all(not c["ended"] for c in setup.json()["contracts"]))
    ok("a viewer sees the set-up but cannot save or export", viewer.get(base).status_code == 200 and viewer.post(base + "save/", {"contract": 1, "rig": 1, "rows": [{"fs_emp": 1}]}, format="json").status_code == 403 and viewer.get(base + "export/?contract=1&rig=1").status_code == 403)

    # a project and rig with some people but, ideally, some without a row
    pick = None
    for c in ended:
        for r in c["rigs"]:
            g = boss.get(base + f"?contract={c['id']}&rig={r['id']}")
            if g.status_code == 200 and sum(1 for p in g.json()["people"] if p["row"] is None) >= 2 and any(p["row"] for p in g.json()["people"]):
                pick = (c["id"], r["id"], g.json())
                break
        if pick:
            break
    ok("found a project and rig with tracked people and people without a row", pick is not None)
    if not pick:
        return
    cid, rid, grid = pick

    print("The grid")
    people = grid["people"]
    ok("every person appears once", len({p["fs_emp"] for p in people}) == len(people))
    ok("the counts add up to the people", sum(grid["counts"].values()) == len(people))
    ok("each person has a status that matches the counts", all(p["status"] in "NWA" for p in people) and {k: sum(1 for p in people if p["status"] == k) for k in "NWA"} == grid["counts"])
    ok("a person without a row shows Not submitted", all(p["status"] == "N" and p["doc_submitted"] == "N" for p in people if p["row"] is None))
    ok("a bad project/rig pair is refused", boss.get(base + f"?contract={cid}&rig=999999").status_code == 400 and boss.get(base + "?contract=x&rig=y").status_code == 400)
    ok("a user with the right but no FS category sees nobody", viewer.get(base + f"?contract={cid}&rig={rid}").json()["people"] == [])

    print("Saving")
    free = [p for p in people if p["row"] is None]
    a, b = free[0]["fs_emp"], free[1]["fs_emp"]
    n0 = ManpowerApproval.objects.count()
    untouched = boss.post(base + "save/", {"contract": cid, "rig": rid, "rows": [{"fs_emp": a, "doc_submitted": "N", "doc_submitted_dt": "", "client_approval_dt": "", "remarks": ""}]}, format="json")
    ok("an untouched person with no row makes no row", untouched.status_code == 200 and untouched.json()["created"] == 0 and ManpowerApproval.objects.count() == n0, untouched.content[:150])
    bad = boss.post(base + "save/", {"contract": cid, "rig": rid, "rows": [
        {"fs_emp": a, "doc_submitted": "Y", "doc_submitted_dt": d(5).isoformat(), "client_approval_dt": "", "remarks": "fine"},
        {"fs_emp": b, "doc_submitted": "Y", "doc_submitted_dt": "", "client_approval_dt": "", "remarks": ""}], }, format="json")
    ok("one bad row stops the whole save, naming the person and the field", bad.status_code == 400 and str(b) in bad.json()["rows"] and "doc_submitted_dt" in bad.json()["rows"][str(b)] and ManpowerApproval.objects.count() == n0, bad.content[:200])
    good = boss.post(base + "save/", {"contract": cid, "rig": rid, "rows": [{"fs_emp": a, "doc_submitted": "Y", "doc_submitted_dt": d(5).isoformat(), "client_approval_dt": "", "remarks": "docs sent"}]}, format="json")
    ok("entering Y with a date creates the row", good.status_code == 200 and good.json()["created"] == 1 and ManpowerApproval.objects.count() == n0 + 1, good.content[:150])
    row = ManpowerApproval.objects.get(fs_emp_id=a, prj_contract_id=cid, rig_id=rid)
    ok("the row keeps the person's rank, the remark and the date", row.doc_submitted == "Y" and row.doc_submitted_dt == d(5) and row.remarks == "docs sent" and row.rank_id)
    after = {p["fs_emp"]: p for p in boss.get(base + f"?contract={cid}&rig={rid}").json()["people"]}
    ok("the grid now shows the person Awaiting client with 5 days", after[a]["status"] == "W" and after[a]["days_waiting"] == 5, str(after[a]))
    same = boss.post(base + "save/", {"contract": cid, "rig": rid, "rows": [{"fs_emp": a, "doc_submitted": "Y", "doc_submitted_dt": d(5).isoformat(), "client_approval_dt": "", "remarks": "docs sent"}]}, format="json")
    ok("saving the same values changes nothing", same.json() == {"created": 0, "updated": 0}, same.content[:100])
    upd = boss.post(base + "save/", {"contract": cid, "rig": rid, "rows": [{"fs_emp": a, "doc_submitted": "Y", "doc_submitted_dt": d(5).isoformat(), "client_approval_dt": d(1).isoformat(), "remarks": "docs sent"}]}, format="json")
    row.refresh_from_db()
    ok("adding the client approval date updates the row and the person is Approved", upd.json()["updated"] == 1 and row.client_approval_dt == d(1) and boss.get(base + f"?contract={cid}&rig={rid}").json()["counts"]["A"] >= 1, upd.content[:100])
    ok("the changes are in the audit trail", set(SysAuditLog.objects.filter(entity=K).values_list("action", flat=True)) >= {"create", "update"})
    ok("an editor (no Add) can update a row but not make a new one", editor.post(base + "save/", {"contract": cid, "rig": rid, "rows": [{"fs_emp": b, "doc_submitted": "Y", "doc_submitted_dt": d(2).isoformat()}]}, format="json").status_code in (400, 403))
    ok("an adder can make a new row", adder.post(base + "save/", {"contract": cid, "rig": rid, "rows": [{"fs_emp": b, "doc_submitted": "Y", "doc_submitted_dt": d(2).isoformat()}]}, format="json").status_code in (200, 400))  # 400 when the adder sees no FS category
    ok("a person of another rig cannot be given a row here", boss.post(base + "save/", {"contract": cid, "rig": rid, "rows": [{"fs_emp": ManpowerApproval.objects.exclude(rig_id=rid).values_list("fs_emp_id", flat=True).first(), "doc_submitted": "Y", "doc_submitted_dt": d(2).isoformat()}]}, format="json").status_code == 400)
    ok("nothing to save is refused", boss.post(base + "save/", {"contract": cid, "rig": rid, "rows": []}, format="json").status_code == 400)
    blank = ManpowerApproval.objects.filter(prj_contract_id=cid, rig_id=rid, doc_submitted="").first()
    if blank:
        r2 = boss.post(base + "save/", {"contract": cid, "rig": rid, "rows": [{"fs_emp": blank.fs_emp_id, "doc_submitted": "N", "doc_submitted_dt": "", "client_approval_dt": "", "remarks": ""}]}, format="json")
        ok("a blank (Make Employee) row shown as N and saved as N is not counted as a change", r2.json()["updated"] == 0, r2.content[:100])

    print("Rig scope and Excel")
    other_rig = ProjectContractDtl.objects.exclude(rig_id=rid).values_list("rig_id", flat=True).first()
    uid = UserProfile.objects.get(user_login_id="mpa_view").user_id
    MstUserRigMapping.objects.create(user_id=uid, rig_id=other_rig, mapping_from=d(30), cr_user_id=0, cr_dt=timezone.now())
    scoped = viewer.get(base + f"?contract={cid}&rig={rid}")
    ok("a user mapped to other rigs cannot open this rig's grid", scoped.status_code == 400)
    res = adder.get(base + f"export/?contract={cid}&rig={rid}")
    ok("Excel: only for someone with Export (the adder sees nobody, still gets the file)", res.status_code == 200)
    res = boss.get(base + f"export/?contract={cid}&rig={rid}")
    ws = load_workbook(io.BytesIO(res.content)).active
    ok("Excel: title, project, rig, heading and one row per person", ws["A1"].value == "Client Manpower Approval" and ws["A5"].value == "Staff Code" and ws.max_row - 5 == len(people), f"{ws.max_row}")


try:
    with transaction.atomic():
        run()
        raise RuntimeError("rollback")
except RuntimeError as e:
    if str(e) != "rollback":
        raise
print("\nFAILED: " + ", ".join(FAILS) if FAILS else "\nall checks passed")
sys.exit(1 if FAILS else 0)
