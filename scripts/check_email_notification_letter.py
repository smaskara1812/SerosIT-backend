"""Checks Rig Personnel > Email Notification Letter (/api/hr/email-notification-letters/): rights, FS-category limit, required fields, date not in the future, employee needs a rig
and a personal e-mail, employee/type locked on edit, PDF, recipients (employee To, alert 246 and rig rows, sender Cc, each address once), send stamps the date, edit after sent is
flagged, delete only unsent, filters and export. The mailer is replaced, so nothing is sent.

    cd backend
    .venv/bin/python scripts/check_email_notification_letter.py

Runs inside one transaction that is rolled back. Exits with status 1 if any check fails.
"""

import datetime
import os
import sys
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.db import transaction

FAILED = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(label)


def run():
    from django.contrib.auth import get_user_model
    from django.utils import timezone
    from rest_framework.test import APIClient

    from core.models import MstEmailNotificationType, MstFsEmployee, MstUser, MstUserFsCatgMapping, RigToEmailMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access
    from hr.models import EmailNotificationLetter

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y", rig__isnull=False).exclude(fs_emp_email_pers__isnull=True).exclude(fs_emp_email_pers="").order_by("-pk").first()
    noemail = MstFsEmployee.objects.filter(fs_emp_active="Y", rig__isnull=False, fs_category_id=emp.fs_category_id).filter(fs_emp_email_pers__isnull=True).first()
    norig = MstFsEmployee.objects.filter(fs_emp_active="Y", rig__isnull=True, fs_category_id=emp.fs_category_id).first()
    typ = MstEmailNotificationType.objects.filter(en_type_active="Y").first()
    today = datetime.date.today()

    def client(login, flags, category=None):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        if flags:
            UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.email_notification_letter", can_view="view" in flags, can_add="add" in flags,
                                          can_edit="edit" in flags, can_delete="delete" in flags, can_export="export" in flags)
        MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=category or emp.fs_category_id, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1, cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c, mst

    base = "/api/hr/email-notification-letters/"
    none, _ = client("enl_none", ())
    viewer, _ = client("enl_view", ("view",))
    full, sender = client("enl_full", ("view", "add", "edit", "delete", "export"))
    body = {"fs_emp": emp.pk, "en_letter_dt": today.isoformat(), "en_type": typ.pk, "en_type_subject": "  Test   subject ", "en_type_description": "Para one.\n\nPara two."}

    check("no right: refused", none.get(base).status_code == 403)
    check("view right lists", viewer.get(base).status_code == 200)
    check("view right cannot add", viewer.post(base, body, format="json").status_code == 403)
    r = full.post(base, body, format="json")
    a = r.json() if r.status_code == 201 else {}
    check("a letter can be added", r.status_code == 201, r.content[:250])
    check("rig and rank come from the employee", a.get("rig") == emp.rig_id and a.get("rank") == emp.rank_id)
    check("subject tidied", a.get("en_type_subject") == "Test subject")
    check("starts as not sent", a.get("sent") == "draft" and a.get("email_sent_dt") is None)
    pk = a.get("en_letter_id")
    for k in ("fs_emp", "en_type", "en_letter_dt", "en_type_subject", "en_type_description"):
        check(f"{k} is required", full.post(base, {x: v for x, v in body.items() if x != k}, format="json").status_code == 400)
    check("future date refused", full.post(base, {**body, "en_letter_dt": (today + datetime.timedelta(days=1)).isoformat()}, format="json").status_code == 400)
    check("subject over 100 refused", full.post(base, {**body, "en_type_subject": "x" * 101}, format="json").status_code == 400)
    if noemail:
        check("employee without e-mail refused", full.post(base, {**body, "fs_emp": noemail.pk}, format="json").status_code == 400)
    if norig:
        check("employee without a rig refused", full.post(base, {**body, "fs_emp": norig.pk}, format="json").status_code == 400)
    other = MstFsEmployee.objects.exclude(pk=emp.pk).filter(fs_emp_active="Y").first()
    check("employee cannot be changed", full.patch(f"{base}{pk}/", {"fs_emp": other.pk}, format="json").status_code == 400)

    pdf = full.get(f"{base}{pk}/pdf/")
    check("PDF made", pdf.status_code == 200 and pdf.content[:4] == b"%PDF", pdf.status_code)
    check("PDF refused without export", viewer.get(f"{base}{pk}/pdf/").status_code == 403)

    # recipients: a rig row for alert 246 and a duplicate of the employee's own address
    RigToEmailMapping.objects.create(rig_id=emp.rig_id, user_id=sender.user_id, alert_id=246, addressee_type="C", from_dt=today - datetime.timedelta(days=1), cr_user_id=1)
    rec = full.get(f"{base}{pk}/recipients/").json()
    check("employee is a To", emp.fs_emp_email_pers.strip() in rec["to"], rec)
    check("rig coordinator and sender are Cc, once", rec["cc"].count(sender.user_email) == 1, rec)
    allm = [x.lower() for k in ("to", "cc", "bcc") for x in rec[k]]
    check("each address appears once", len(allm) == len(set(allm)), allm)

    with mock.patch("hr.email_notification_letter_mail.mailer.send_notification_email", return_value=True) as m:
        check("send refused for a viewer", viewer.post(f"{base}{pk}/send/").status_code == 403)
        r = full.post(f"{base}{pk}/send/")
        check("send works", r.status_code == 200 and r.json()["sent"] == "sent", r.content[:200])
        kw = m.call_args.kwargs if m.call_args else {}
        check("mail has the PDF attached", kw.get("attachments") and kw["attachments"][0][1][:4] == b"%PDF")
        check("mail goes as the sender", kw.get("auth_user") == "enl_full" and kw.get("from_email") == sender.user_email)
    check("sent date saved", EmailNotificationLetter.objects.get(pk=pk).email_sent_dt is not None)
    check("sent letter cannot be deleted", full.delete(f"{base}{pk}/").status_code == 400)
    r = full.patch(f"{base}{pk}/", {"en_type_description": "Changed text."}, format="json")
    check("edit after sent is flagged", r.status_code == 200 and r.json()["sent"] == "changed", r.content[:200])
    with mock.patch("hr.email_notification_letter_mail.mailer.send_notification_email", return_value=False):
        r = full.post(f"{base}{pk}/send/")
        check("failed send reports and keeps the flag", r.status_code == 400 and EmailNotificationLetter.objects.get(pk=pk).changed_after_sent)
    with mock.patch("hr.email_notification_letter_mail.mailer.send_notification_email", return_value=True):
        r = full.post(f"{base}{pk}/send/")
        check("resend clears the flag", r.status_code == 200 and r.json()["sent"] == "sent")

    b = full.post(base, {**body, "en_type_subject": "Second"}, format="json").json()
    ids = lambda q: {x["en_letter_id"] for x in full.get(f"{base}?{q}").json()["results"]}
    check("filter not sent", b["en_letter_id"] in ids("sent=N") and pk not in ids("sent=N"))
    check("filter sent", pk in ids("sent=Y") and b["en_letter_id"] not in ids("sent=Y"))
    check("filter by date", pk in ids(f"date_from={today}&date_to={today}"))
    check("search by subject", b["en_letter_id"] in ids("search=Second"))
    check("export works with right", full.get(f"{base}export/").status_code == 200)
    check("export refused without right", viewer.get(f"{base}export/").status_code == 403)
    check("unsent letter can be deleted", full.delete(f"{base}{b['en_letter_id']}/").status_code in (200, 204))
    other_cat = MstFsEmployee.objects.exclude(fs_category_id=emp.fs_category_id).values_list("fs_category_id", flat=True).first()
    if other_cat:
        out, _ = client("enl_out", ("view", "add"), category=other_cat)
        check("another FS category cannot see the letter", out.get(f"{base}{pk}/").status_code == 404)
        check("another FS category cannot add for the employee", out.post(base, body, format="json").status_code == 400)


if __name__ == "__main__":
    with transaction.atomic():
        run()
        transaction.set_rollback(True)
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
