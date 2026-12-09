"""Mailing an Email Notification Letter (legacy "Send Mail" on rfrmEmail_Notification_Letter, alert 246 "Email Notification").

Who gets it (the legacy rule, with the rig's crew coordinators now kept in Rig Alert Recipients):
  To   the employee's personal e-mail, plus the To people of alert 246 (Alert To Users) and of the rig's rows for alert 246
  Cc   the Cc people of alert 246 and of the rig's rows (this is where the rig's crew coordinators go), plus the person who sends it
  Bcc  the Bcc people of alert 246 and of the rig's rows
Each address once, in the strongest kind it was given. The mail goes as the signed-in person (their cached sign-in password), else through the shared account, like
the approval mail; it follows the mail redirect and is recorded in the E-mail Log. The letter is attached as a PDF. The legacy "read receipt" is not carried: the
mailer has no such option.
"""

from html import escape

from django.utils import timezone

from core import mail_credentials, mailer
from core.drilling_info_not_entered import RANK, recipients_for_rig
from core.models import MstUser
from hr import email_notification_letter_pdf as pdf

ALERT_ID = 246  # the legacy alert for this letter; alerts keep their legacy ids


def recipients(letter, sender):
    """{to, cc, bcc} as lists, without sending anything (the page shows them before the mail goes)."""
    best = {}

    def add(kind, email):
        email = (email or "").strip()
        if not email:
            return
        k = email.lower()
        if k not in best or RANK[kind] < RANK[best[k][0]]:
            best[k] = (kind, email)

    add("to", letter.fs_emp.fs_emp_email_pers)
    got = recipients_for_rig(ALERT_ID, letter.rig_id, timezone.now().date())
    for kind in ("to", "cc", "bcc"):
        for e in got[kind]:
            add(kind, e)
    if sender is not None:
        add("cc", sender.user_email)
    out = {"to": [], "cc": [], "bcc": []}
    for kind, email in best.values():
        out[kind].append(email)
    return out


def problems(letter):
    out = []
    if not (letter.fs_emp.fs_emp_email_pers or "").strip():
        out.append("The employee has no personal e-mail address.")
    if not letter.en_type_subject.strip() or not letter.en_type_description.strip():
        out.append("The subject and the text must be filled in.")
    return out


def build_body(letter):
    emp = letter.fs_emp
    name = " ".join(p for p in (emp.fs_emp_fname, emp.fs_emp_mname, emp.fs_emp_lname) if p)
    g = pdf.greeting(letter)
    text = escape(letter.en_type_description.strip()).replace("\r\n", "\n").replace("\n", "<br>")
    rows = "".join(f"<tr><td style='padding:2px 14px 2px 0;color:#626978'><b>{k}</b></td><td>{escape(str(v or ''))}</td></tr>" for k, v in
                   (("Name", name), ("Employee ID", emp.fs_emp_staff_id), ("Designation", letter.rank.rank_name), ("Rig", letter.rig.rig_name)))
    return (
        "<div style='font-family:Arial,sans-serif;font-size:14px;color:#1d2433;max-width:640px'>"
        f"<table style='border-collapse:collapse;margin-bottom:14px'>{rows}</table>"
        f"<p style='margin:0 0 14px'><b>Subject:</b> {escape(letter.en_type_subject)}</p>"
        + (f"<p style='margin:0 0 12px'>{escape(g)}</p>" if g else "")
        + f"<p style='margin:0 0 18px;line-height:1.55'>{text}</p>"
        "<p style='color:#858c9a;font-size:12px;margin-top:22px'>The letter is attached as a PDF. This is an automated message from Seros-IS.</p></div>"
    )


def send(letter, user_id):
    """Mails the letter. Returns (ok, error, recipients). On success the sent date and sender are saved on the letter."""
    sender = MstUser.objects.filter(user_id=user_id).first() if user_id else None
    bad = problems(letter)
    if bad:
        return False, " ".join(bad), None
    rec = recipients(letter, sender)
    ok = mailer.send_notification_email(
        subject=letter.en_type_subject, body=build_body(letter), is_html=True, to=rec["to"], cc=rec["cc"], bcc=rec["bcc"],
        from_email=sender.user_email if sender else None, auth_user=sender.user_login_id if sender else None,
        auth_password=mail_credentials.fetch(user_id) if user_id else None, trigger=f"Email Notification Letter #{letter.pk}",
        trigger_code="hr.email_notification_letter", sent_by_user_id=user_id, attachments=[(pdf.file_name(letter), pdf.render_pdf(letter), "application/pdf")],
    )
    if not ok:
        return False, "The mail could not be sent. The E-mail Log has the reason.", rec
    letter.email_sent_dt = timezone.now().replace(microsecond=0)
    letter.email_sent_by_user_id = user_id
    letter.changed_after_sent = False
    letter.save(update_fields=["email_sent_dt", "email_sent_by_user_id", "changed_after_sent"])
    return True, "", rec
