"""Accepting an offer letter on screen: the signing link, what the applicant is shown, what is kept, and what acceptance changes.

The flow (public side in hr/public_offer_views.py, HR side on the Print Offer Letter page):
  1. HR mails the applicant his letter. The mail carries the PDF and a link `/offer/<token>`. Only the token's SHA-256 is stored.
  2. The applicant opens the link on a phone or computer, asks for a code, gets it by e-mail (to the address the letter went to) and enters it.
  3. He reads the letter (a copy of exactly what was mailed is kept: pdf_path + pdf_sha256) and the Most Important Terms and Conditions (MITC), draws his
     signature, types his name, ticks the box and presses "Acknowledge and accept offer". Or he declines.
  4. Acceptance does exactly what HR choosing "Accepted" on the Offer Letter page does (`apply_response`): the letter's response becomes Accepted and the
     applicant's status A. A certificate PDF (signature, name, time, address, device, terms, letter fingerprint) is kept and mailed to him and to HR.
  5. Applicants who cannot sign on screen (HR says about 5 in 100) are accepted by hand: HR records how (a paper copy, a call, no device ...) with a note and an
     optional scan (`record_manual`). Same status result, same record, method M.

Safety limits, the same shape as the candidate data-request form (hr/onboarding.py): a code is mailed to the ONE address on the letter, lives 10 minutes, may be
sent 3 times an hour and tried 5 times, then the link locks; the form session ends after 60 minutes idle (12 hours at most); a wrong, expired, answered or
cancelled link all answer the same way. A link also ends when HR sends a newer one, revises the letter, records an answer by hand, or the letter is closed.
The MITC text below is a DRAFT placeholder (MITC_VERSION says so): it will be replaced by the approved wording; every acceptance keeps the version and the exact
text that was shown.
"""

import base64
import hashlib
import io
import logging
import os
from datetime import timedelta
from html import escape

from django.conf import settings
from django.core import signing
from django.utils import timezone

from core.client_ip import client_ip
from hr import onboarding as ob
from hr.models import FsNewApplDtl, FsOfferLetter, FsOfferLetterAcceptance

log = logging.getLogger("hr.offer_acceptance")

FOLDER = "offer_acceptance"
SESSION_SALT = "hr.offer_acceptance.session"
OTP_MINUTES, OTP_SENDS_PER_HOUR, OTP_TRIES = ob.OTP_MINUTES, ob.OTP_SENDS_PER_HOUR, ob.OTP_TRIES
SESSION_IDLE_SECONDS, SESSION_MAX_SECONDS = ob.SESSION_IDLE_SECONDS, ob.SESSION_MAX_SECONDS
SIGNATURE_MAX_BYTES = 300 * 1024
SIGNATURE_MIN_INK = 150  # pixels that are not transparent: a dot or an accidental touch is not a signature
SCAN_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png")
RESPONSE_TO_APPLICANT = {"N": "N", "A": "A", "D": "R", "C": "C"}  # the letter's response is the applicant's status (legacy rule)

MANUAL_REASONS = {
    "paper": "Signed a paper copy",
    "no_device": "No phone, computer or internet",
    "call": "Accepted by phone or in person",
    "other": "Other reason",
}
NOTE_REQUIRED_FOR = ("call", "other")

from .mitc_default import MITC_POINTS, MITC_TITLE, MITC_VERSION  # noqa: E402  (the draft wording; the live wording is the active row of the MITC master)


def current_terms():
    """(version, numbered text) of the active MITC version, which a new signing link copies. Falls back to the draft wording if the master has no active row."""
    from core.models import MstMitc

    row = MstMitc.objects.filter(mitc_active="Y").order_by("-mitc_id").first()
    if row and (row.mitc_points or "").strip():
        points, version = [ln.strip() for ln in row.mitc_points.splitlines() if ln.strip()], row.mitc_version
    else:
        points, version = list(MITC_POINTS), MITC_VERSION
    return version, "\n".join(f"{i}. {p}" for i, p in enumerate(points, 1))


def mitc_text():
    return current_terms()[1]


def link_days():
    return int(getattr(settings, "OFFER_LINK_DAYS", 7) or 7)


# ── who may be sent a link, and the answer ───────────────────────────────────────────────────────────────────────────────────────────────

def send_problems(letter):
    """Why a link cannot be sent for this letter (empty list when it can): the letter must still be waiting for the applicant's answer."""
    out = []
    appl = letter.fs_new_appl
    if appl.fs_new_appl_status == "J":
        out.append("The applicant has already joined.")
    elif (letter.response_status or "N") != "N":
        label = {"A": "accepted", "D": "declined", "C": "closed"}.get(letter.response_status, "answered")
        out.append(f"This offer is already {label}.")
    elif appl.fs_new_appl_status != "N":
        out.append("The applicant is no longer New, so the offer cannot be answered.")
    return out


def apply_response(letter, value, uid):
    """The one place an applicant's answer (N / A / D / C) is written: the letter's response, and the applicant's status that follows from it. Used by HR choosing a
    response on the Offer Letter page, by the applicant accepting or declining on screen, and by a manual acceptance. A response replaces any automatic close, and ends
    every signing link still open (the question has been answered). The caller wraps it in a transaction."""
    now = timezone.now()
    letter.response_status, letter.mod_user_id, letter.mod_dt, letter.auto_closed_dt = value, uid, now, None
    letter.save(update_fields=["response_status", "mod_user_id", "mod_dt", "auto_closed_dt"])
    FsNewApplDtl.objects.filter(pk=letter.fs_new_appl_id).update(fs_new_appl_status=RESPONSE_TO_APPLICANT[value], mod_user_id=uid, mod_dt=now)
    cancel_live_links(letter.pk)


def cancel_live_links(letter_pk):
    """Ends every signing link of this letter that is still waiting. Returns how many were ended."""
    return FsOfferLetterAcceptance.objects.filter(offer_letter_id=letter_pk, method="E", state="S").update(state="X")


# ── a link: states ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def is_open(row):
    """Can the signing page still be used with this link?"""
    return row.method == "E" and row.state == "S" and bool(row.expires_dt) and row.expires_dt >= timezone.now()


def status_of(row):
    """(key, label) for HR: what became of the most recent attempt."""
    if row is None:
        return "not_sent", "Not sent"
    if row.method == "M":
        return "offline", "Accepted offline"
    if row.state == "A":
        return "signed", "Signed"
    if row.state == "D":
        return "declined", "Declined"
    if row.state == "X":
        return "cancelled", "Link cancelled"
    if row.expires_dt and row.expires_dt < timezone.now():
        return "expired", "Link expired"
    if row.locked:
        return "locked", "Locked"
    if row.opened_dt:
        return "opened", "Opened"
    return "sent", "Sent"


def latest(letter):
    """The newest acceptance row of a letter (uses a prefetch when there is one)."""
    rows = list(letter.acceptances.all())
    return max(rows, key=lambda r: r.pk) if rows else None


# ── token, code, session ─────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _otp_hash(row, code):
    return hashlib.sha256(f"offer:{row.pk}:{code}:{settings.SECRET_KEY}".encode()).hexdigest()


def set_code(row, code):
    row.otp_hash = _otp_hash(row, code)
    row.otp_expires_dt = timezone.now() + timedelta(minutes=OTP_MINUTES)


def code_matches(row, code):
    if not row.otp_hash or not row.otp_expires_dt or row.otp_expires_dt < timezone.now():
        return False
    import secrets

    return secrets.compare_digest(row.otp_hash, _otp_hash(row, (code or "").strip()))


def issue_session(row, first=None):
    return signing.dumps({"a": row.pk, "n": row.session_nonce, "t0": first or int(timezone.now().timestamp())}, salt=SESSION_SALT)


def read_session(row, session):
    try:
        data = signing.loads(session or "", salt=SESSION_SALT, max_age=SESSION_IDLE_SECONDS)
    except signing.BadSignature:
        return None
    if data.get("a") != row.pk or not row.session_nonce or data.get("n") != row.session_nonce:
        return None
    first = int(data.get("t0") or 0)
    return None if timezone.now().timestamp() - first > SESSION_MAX_SECONDS else first


def link_for(token, request=None):
    return f"{ob.base_url(request)}/offer/{token}"


# ── files ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _abs(rel):
    return os.path.join(settings.MEDIA_ROOT, rel)


def _write(rel, data):
    os.makedirs(os.path.dirname(_abs(rel)), exist_ok=True)
    with open(_abs(rel), "wb") as out:
        out.write(data)
    return rel


def read_file(rel):
    """The bytes of a stored file, or None when the path is empty or the file is gone."""
    if not rel:
        return None
    try:
        with open(_abs(rel), "rb") as f:
            return f.read()
    except OSError:
        return None


# ── sending ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

class LinkMailFailed(Exception):
    pass


def issue_link(letter, user_id, request, pdf_bytes):
    """Creates the signing link for this letter, mails it with the PDF attached, and records that the letter was sent (offer_letter_status S, or R when it had been
    sent before). Every older live link of the letter ends. Returns the new acceptance row. Raises LinkMailFailed (and leaves nothing behind) when the mail does
    not go out."""
    email = (letter.fs_new_appl.fs_emp_email_pers or "").strip()
    token = ob.new_token()
    now = timezone.now()
    terms = current_terms()
    row = FsOfferLetterAcceptance.objects.create(
        offer_letter=letter, method="E", state="S", token_hash=ob.hash_token(token), email_id=email, expires_dt=now + timedelta(days=link_days()),
        mitc_version=terms[0], mitc_text=terms[1], pdf_sha256=hashlib.sha256(pdf_bytes).hexdigest(), cr_user_id=user_id, cr_dt=now,
    )
    row.pdf_path = _write(f"{FOLDER}/letter_{row.pk}.pdf", pdf_bytes)
    row.save(update_fields=["pdf_path"])
    FsOfferLetterAcceptance.objects.filter(offer_letter=letter, method="E", state="S").exclude(pk=row.pk).update(state="X")
    if not send_link_mail(row, letter, link_for(token, request), pdf_bytes):
        row.state = "X"
        row.save(update_fields=["state"])
        raise LinkMailFailed("The mail could not be sent. Please try again in a few minutes.")
    row.last_mail_dt = timezone.now()
    row.save(update_fields=["last_mail_dt"])
    new_status = "R" if letter.offer_letter_status in ("S", "R", "C") else "S"
    FsOfferLetter.objects.filter(pk=letter.pk).update(offer_letter_status=new_status)
    letter.offer_letter_status = new_status
    return row


def _send(subject, html, text, to, trigger_code, attachments=None):
    """One automatic mail through the designated sender (Email Log and the mail redirect rules apply, like every automatic mail). Never raises."""
    try:
        from core.mailer import send_scheduled_email

        from . import mail_theme

        recipients = [to] if isinstance(to, str) else list(to or [])  # one address as text, or a list of them
        result = send_scheduled_email(
            subject, html, text, to=[a for a in recipients if a], trigger="Offer letter", trigger_code=trigger_code, designated=True, inline_images=mail_theme.logo_image(),
            attachments=attachments,
        )
        return bool(result.get("ok"))
    except Exception:
        log.exception("offer letter mail %r failed", trigger_code)
        return False


def _name(letter):
    return str(letter.fs_new_appl)


def send_link_mail(row, letter, link, pdf_bytes):
    from . import mail_theme as t

    name, days = _name(letter), link_days()
    body = (
        f'<p style="margin:0 0 16px 0;font-size:16px;color:{t.NAVY_800};">Dear <b>{escape(name)}</b>,</p>'
        '<p style="margin:0 0 6px 0;">Congratulations. Seros is pleased to offer you employment. Your <b>offer letter</b> is attached to this mail. '
        "Please read it, and then accept it online using the button below. It works on a phone or a computer and takes about two minutes.</p>"
        + t.button(link, "Read and accept my offer")
        + f'<p style="margin:26px 0 8px 0;font-size:12px;font-weight:700;letter-spacing:2px;text-transform:uppercase;color:{t.OCEAN};">What to expect</p>'
        + t.steps([
            "Open the link and confirm it is you with a code we email to this address.",
            "Read your offer letter and the most important terms and conditions.",
            "Sign with your finger or mouse, tick the box and press Accept.",
        ])
        + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:10px;"><tr><td bgcolor="{t.NAVY_50}" '
        f'style="border:1px solid {t.NAVY_100};border-radius:12px;padding:14px 16px;font-size:13px;line-height:20px;color:{t.GRAPHITE_500};">'
        f"This link works for <b>{days} {'day' if days == 1 else 'days'}</b> and only for this email address. Please do not forward it. "
        "If you cannot use a phone or computer, tell our HR team and they will help you accept in another way.<br>"
        f'If the button does not work, copy this address into your browser:<br><a href="{escape(link, quote=True)}" style="color:{t.NAVY_600};word-break:break-all;">{escape(link)}</a>'
        "</td></tr></table>"
        f'<p style="margin:22px 0 0 0;">Regards,<br><b style="color:{t.NAVY_700};">HR team, Seros</b></p>'
    )
    html = t.render("Your offer letter", body, preheader="Your offer letter is attached. Read it and accept online in two minutes.", eyebrow="Offer of employment")
    text = (
        f"Dear {name},\n\nCongratulations. Seros is pleased to offer you employment. Your offer letter is attached. Please read it and accept it online: {link}\n\n"
        f"You will confirm it is you with a code we email to this address. The link works for {days} days and only for this address. Do not forward it.\n"
        "If you cannot use a phone or computer, tell our HR team and they will help you accept another way.\n\nRegards,\nHR team, Seros"
    )
    return _send("Seros: your offer letter", html, text, row.email_id, "hr.offer_letter_link", attachments=[(file_name(letter), pdf_bytes, "application/pdf")])


def signed_file_name(letter):
    return f"Signed Offer Letter - {str(letter.fs_new_appl)}.pdf"


def file_name(letter):
    from hr import offer_letter_pdf

    return offer_letter_pdf.file_name(letter)


def send_code_mail(row, letter, code):
    from . import mail_theme as t

    body = (
        f'<p style="margin:0 0 6px 0;font-size:16px;color:{t.NAVY_800};">Dear <b>{escape(_name(letter))}</b>,</p>'
        '<p style="margin:0;">Use this code to confirm it is you and open your offer letter.</p>'
        + t.code_box(code)
        + f'<p style="margin:0;text-align:center;font-size:13px;color:{t.GRAPHITE_500};">The code works for <b>{OTP_MINUTES} minutes</b>.</p>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="margin-top:24px;"><tr><td bgcolor="{t.NAVY_50}" '
        f'style="border:1px solid {t.NAVY_100};border-radius:12px;padding:14px 16px;font-size:13px;line-height:20px;color:{t.GRAPHITE_500};">'
        "<b>Keep it to yourself.</b> Seros will never ask you for this code. If you did not ask for it, you can ignore this mail."
        "</td></tr></table>"
    )
    html = t.render("Your verification code", body, preheader=f"Your code is {code}. It works for {OTP_MINUTES} minutes.", eyebrow="Offer of employment")
    text = f"Dear {_name(letter)},\n\nYour code is {code}. It works for {OTP_MINUTES} minutes.\nKeep it to yourself. If you did not ask for it, ignore this mail."
    return _send("Your verification code", html, text, row.email_id, "hr.offer_letter_code")


def _stamp(moment):
    return moment.strftime("%d %b %Y, %H:%M") if moment else ""


def send_answer_mails(row, letter, certificate=None, signed_letter=None):
    """After an answer on screen: a confirmation to the applicant (with his letter and the certificate when he accepted) and a note to the HR people who
    made and approved the letter. Best effort: a mail problem never undoes the answer. Returns whether the applicant's mail went."""
    from core.models import MstUser

    from . import mail_theme as t

    accepted = row.state == "A"
    name = _name(letter)
    when = _stamp(row.response_dt)
    attachments = []
    letter_pdf = signed_letter or read_file(row.pdf_path)
    if accepted and letter_pdf:
        attachments.append((signed_file_name(letter) if signed_letter else file_name(letter), letter_pdf, "application/pdf"))
    if accepted and certificate:
        attachments.append(("Offer acceptance certificate.pdf", certificate, "application/pdf"))
    if accepted:
        body = (
            f'<p style="margin:0 0 16px 0;font-size:16px;color:{t.NAVY_800};">Dear <b>{escape(name)}</b>,</p>'
            f'<p style="margin:0 0 6px 0;">Thank you. We have received your acceptance of the offer, signed on {escape(when)}. Your signed offer letter and the acceptance certificate are attached for your records.</p>'
            f'<p style="margin:14px 0 0 0;">Our HR team will be in touch about your joining.</p>'
            f'<p style="margin:22px 0 0 0;">Regards,<br><b style="color:{t.NAVY_700};">HR team, Seros</b></p>'
        )
        subject, title, trig = "Seros: we have received your acceptance", "We have received your acceptance", "hr.offer_letter_accepted"
        text = f"Dear {name},\n\nThank you. We have received your acceptance of the offer, signed on {when}. Your letter and the certificate are attached.\n\nRegards,\nHR team, Seros"
    else:
        body = (
            f'<p style="margin:0 0 16px 0;font-size:16px;color:{t.NAVY_800};">Dear <b>{escape(name)}</b>,</p>'
            f'<p style="margin:0;">We have noted on {escape(when)} that you have declined the offer. Thank you for letting us know.</p>'
            f'<p style="margin:22px 0 0 0;">Regards,<br><b style="color:{t.NAVY_700};">HR team, Seros</b></p>'
        )
        subject, title, trig = "Seros: we have noted your reply", "We have noted your reply", "hr.offer_letter_declined"
        text = f"Dear {name},\n\nWe have noted on {when} that you have declined the offer. Thank you for letting us know.\n\nRegards,\nHR team, Seros"
    went = _send(subject, t.render(title, body, preheader=title, eyebrow="Offer of employment"), text, row.email_id, trig, attachments=attachments or None)

    people = {u.user_email for u in MstUser.objects.filter(pk__in=[x for x in (letter.cr_user_id, letter.l1_user_id) if x]) if u.user_email}
    if people:
        verb = "accepted" if accepted else "declined"
        hr_body = (
            f'<p style="margin:0 0 12px 0;">{escape(name)} has <b>{verb}</b> the offer letter on screen, on {escape(when)}.</p>'
            + ("<p style=\"margin:0;\">The letter's response is now <b>Accepted</b> and the applicant is Accepted. The signed letter and the certificate are attached.</p>" if accepted
               else f'<p style="margin:0;">The letter\'s response is now <b>Declined</b>.{(" Reason: " + escape(row.decline_reason)) if row.decline_reason else ""}</p>')
        )
        _send(f"Offer letter {verb}: {name}", t.render(f"Offer {verb}", hr_body, preheader=f"{name} has {verb} the offer.", eyebrow="Offer letter"),
              f"{name} has {verb} the offer letter on screen, on {when}.", list(people), "hr.offer_letter_answer_hr",
              attachments=([a for a in ([(signed_file_name(letter), signed_letter, "application/pdf")] if signed_letter else [])
                            + [("Offer acceptance certificate.pdf", certificate, "application/pdf")]] if accepted and certificate else None))
    return went


# ── the answer ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def clean_signature(data_url):
    """The drawn signature as clean PNG bytes, or (None, message). Accepts a PNG data URL from the signature pad; re-encodes it (so nothing else in the upload
    is kept) and refuses an empty or tiny drawing."""
    from PIL import Image

    text = str(data_url or "")
    if not text.startswith("data:image/png;base64,"):
        return None, "Please sign in the box."
    try:
        raw = base64.b64decode(text.split(",", 1)[1], validate=True)
    except Exception:
        return None, "The signature could not be read. Please sign again."
    if len(raw) > SIGNATURE_MAX_BYTES:
        return None, "The signature is too large. Please sign again."
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:
        return None, "The signature could not be read. Please sign again."
    if img.format != "PNG" or not (50 <= img.width <= 1600 and 30 <= img.height <= 900):
        return None, "The signature could not be read. Please sign again."
    img = img.convert("RGBA")
    alpha = img.getchannel("A")
    box = alpha.point(lambda v: 255 if v > 40 else 0).getbbox()
    ink = sum(1 for v in alpha.getdata() if v > 40)
    if not box or ink < SIGNATURE_MIN_INK or (box[2] - box[0]) < 25:
        return None, "Please sign in the box with your finger or mouse."
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue(), None


def clean_typed_name(value):
    import re

    name = re.sub(r"\s+", " ", str(value or "")).strip()
    if len(name) < 3 or len(name) > 100 or not re.fullmatch(r"[A-Za-z .'\-]+", name):
        return None
    return name


def letter_is_answerable(letter):
    return not send_problems(letter) and letter.cr_status == "F" and letter.l1_approval_status == "A"


def _context(request):
    return client_ip(request) or "", str(request.META.get("HTTP_USER_AGENT", ""))[:255]


def stamp_signed_letter(letter_pdf, signature_png, when):
    """The mailed letter with the applicant's signature and the date put on its own signature line (the line records its place in the PDF's Keywords). A letter
    without that mark (sent before this existed) gets one extra last page with the signature instead. Returns PDF bytes."""
    from pypdf import PdfReader, PdfWriter
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas

    from core.pdf_reportlab import FONT, FONT_BOLD, register_fonts, text

    from .offer_letter_pdf import SIGN_MARK

    register_fonts()
    reader = PdfReader(io.BytesIO(letter_pdf))
    writer = PdfWriter(clone_from=reader)
    mark = str((reader.metadata or {}).get("/Keywords", "") or "")
    iw, ih = ImageReader(io.BytesIO(signature_png)).getSize()
    page_no = x = y = None
    if mark.startswith(SIGN_MARK + ":"):
        try:
            _, page_no, x, y = mark.split(":")
            page_no, x, y = int(page_no), float(x), float(y)
        except ValueError:
            page_no = None
    date_text = when.strftime("%d %b %Y")
    if page_no and 1 <= page_no <= len(writer.pages):
        box_w, box_h = 68 * mm, 14 * mm
        scale = min(box_w / iw, box_h / ih)
        overlay = io.BytesIO()
        c = canvas.Canvas(overlay, pagesize=A4)
        c.drawImage(ImageReader(io.BytesIO(signature_png)), x + 22 * mm, y + 3.4 * mm, width=iw * scale, height=ih * scale, mask="auto")
        c.setFont(FONT, 10)
        c.drawString(x + 112 * mm, y + 3.8 * mm, text(date_text))
        c.save()
        overlay.seek(0)
        writer.pages[page_no - 1].merge_page(PdfReader(overlay).pages[0])
    else:
        extra = io.BytesIO()
        c = canvas.Canvas(extra, pagesize=A4)
        c.setFont(FONT_BOLD, 13)
        c.drawString(20 * mm, 265 * mm, "Acceptance by the applicant")
        c.setFont(FONT, 10)
        c.drawString(20 * mm, 257 * mm, text(f"Signed electronically on {date_text}."))
        scale = min(70 * mm / iw, 28 * mm / ih)
        c.drawImage(ImageReader(io.BytesIO(signature_png)), 20 * mm, 220 * mm, width=iw * scale, height=ih * scale, mask="auto")
        c.save()
        extra.seek(0)
        writer.add_page(PdfReader(extra).pages[0])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def accept(row, request, typed_name, signature_png):
    """The applicant accepts on screen. `typed_name` and `signature_png` are already checked. Returns the finished row."""
    from django.db import transaction

    from core import audit as _audit

    letter = row.offer_letter
    ip, agent = _context(request)
    with transaction.atomic():
        row.state, row.response_dt, row.typed_name, row.ip_address, row.user_agent = "A", timezone.now(), typed_name, ip, agent
        row.signature_path = _write(f"{FOLDER}/signature_{row.pk}.png", signature_png)
        row.otp_hash, row.otp_expires_dt = "", None
        certificate = render_certificate(row, letter, signature_png)
        row.signed_pdf_path = _write(f"{FOLDER}/certificate_{row.pk}.pdf", certificate)
        signed_letter = None
        mailed = read_file(row.pdf_path)
        if mailed:
            signed_letter = stamp_signed_letter(mailed, signature_png, row.response_dt)
            row.signed_letter_path = _write(f"{FOLDER}/signed_letter_{row.pk}.pdf", signed_letter)
        row.save()
        apply_response(letter, "A", None)
    _audit.record_action(None, "update", "hr.fs_offer_letter_print", letter.pk, f"{letter.fs_new_appl} — offer letter {letter.fs_offer_letter_dt}",
                         {"response_status": {"old": "N", "new": "A"}, "applicant_status": {"old": "N", "new": "A"}},
                         target=letter, note="Accepted by the applicant on screen (signed, e-mail code confirmed).")
    row.confirmation_sent = send_answer_mails(row, letter, certificate, signed_letter)  # not a column: only tells the page whether it may say a copy was mailed
    return row


def decline(row, request, reason):
    from django.db import transaction

    from core import audit as _audit

    letter = row.offer_letter
    ip, agent = _context(request)
    with transaction.atomic():
        row.state, row.response_dt, row.decline_reason, row.ip_address, row.user_agent = "D", timezone.now(), str(reason or "").strip()[:500], ip, agent
        row.otp_hash, row.otp_expires_dt = "", None
        row.save()
        apply_response(letter, "D", None)
    _audit.record_action(None, "update", "hr.fs_offer_letter_print", letter.pk, f"{letter.fs_new_appl} — offer letter {letter.fs_offer_letter_dt}",
                         {"response_status": {"old": "N", "new": "D"}, "applicant_status": {"old": "N", "new": "R"}},
                         target=letter, note="Declined by the applicant on screen." + (f" Reason: {row.decline_reason}" if row.decline_reason else ""))
    row.confirmation_sent = send_answer_mails(row, letter)
    return row


def record_manual(letter, user_id, reason, note, scan_file=None):
    """HR records an acceptance without an on-screen signature. Returns (row, error). The scan (optional) is checked like any other upload."""
    from django.db import transaction

    from core.media_uploads import save_media_file

    if reason not in MANUAL_REASONS:
        return None, "Choose how the offer was accepted."
    note = str(note or "").strip()[:500]
    if reason in NOTE_REQUIRED_FOR and len(note) < 3:
        return None, "Write a short note about how and when the applicant accepted."
    problems = send_problems(letter)
    if problems:
        return None, problems[0]
    now = timezone.now()
    with transaction.atomic():
        row = FsOfferLetterAcceptance.objects.create(
            offer_letter=letter, method="M", state="A", email_id="", manual_reason=reason, manual_note=note, response_dt=now, cr_user_id=user_id, cr_dt=now,
            mitc_version="", mitc_text="",
        )
        if scan_file is not None:
            path, error = save_media_file(scan_file, FOLDER, f"manual_scan_{row.pk}", allowed_extensions=SCAN_EXTENSIONS, max_size_mb=10)
            if error:
                transaction.set_rollback(True)
                return None, error
            row.manual_scan_path = path
            row.save(update_fields=["manual_scan_path"])
        apply_response(letter, "A", user_id)
    return row, None


# ── the certificate ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def render_certificate(row, letter, signature_png):
    """One page: who accepted, when, from where, which letter (its fingerprint) and which terms, with the signature."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.lib.utils import ImageReader
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from core.pdf_reportlab import FONT, FONT_BOLD, register_fonts, text

    register_fonts()
    appl = letter.fs_new_appl
    title = ParagraphStyle("t", fontName=FONT_BOLD, fontSize=15, leading=19, spaceAfter=3)
    sub = ParagraphStyle("s", fontName=FONT, fontSize=9.5, leading=13, textColor=colors.HexColor("#555555"), spaceAfter=10)
    cell = ParagraphStyle("c", fontName=FONT, fontSize=9.3, leading=12.5)
    cellb = ParagraphStyle("cb", fontName=FONT_BOLD, fontSize=9.3, leading=12.5)
    small = ParagraphStyle("sm", fontName=FONT, fontSize=8.3, leading=11, textColor=colors.HexColor("#444444"))
    head = ParagraphStyle("h", fontName=FONT_BOLD, fontSize=10.5, leading=14, spaceBefore=10, spaceAfter=3)
    facts = [
        ("Applicant", f"{appl} (application {appl.fs_new_appl_no})"),
        ("Offer letter", f"dated {letter.fs_offer_letter_dt:%d %b %Y}, for {letter.rank.rank_name}, joining {letter.fs_offer_letter_doj:%d %b %Y}"),
        ("Accepted on", f"{_stamp(row.response_dt)} (IST)"),
        ("Name typed by the applicant", row.typed_name),
        ("E-mail the code was sent to", row.email_id),
        ("Code confirmed at", _stamp(row.verified_dt) + " (IST)" if row.verified_dt else ""),
        ("Address and device", f"{row.ip_address or 'not available'} · {row.user_agent or 'not available'}"),
        ("Fingerprint of the letter shown (SHA-256)", row.pdf_sha256),
        ("Terms accepted", f"{MITC_TITLE}, version {row.mitc_version}"),
        ("Reference", f"link {row.pk}"),
    ]
    table = Table([[Paragraph(text(k), cellb), Paragraph(text(v or "—"), cell)] for k, v in facts], colWidths=[52 * mm, 118 * mm])
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#cccccc")),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    w, h = ImageReader(io.BytesIO(signature_png)).getSize()
    width = min(70 * mm, w * 0.264)
    sig = Image(io.BytesIO(signature_png), width=width, height=width * h / w)
    story = [Paragraph("Offer letter acceptance certificate", title), Paragraph(text("Seros Energy Private Limited · record of an on-screen acceptance"), sub), table,
             Paragraph("Signature of the applicant", head), sig, Spacer(1, 2 * mm), Paragraph(text(row.typed_name), cellb),
             Paragraph(f"{MITC_TITLE} (version {text(row.mitc_version)}), as shown and accepted", head)]
    story += [Paragraph(text(line), small) for line in row.mitc_text.splitlines() if line.strip()]
    buf = io.BytesIO()
    from .offer_letter_pdf import _page_decorator

    decorate = _page_decorator(True)  # the same Seros letterhead (header and footer images) as the offer letter; blank if the images are missing
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=33 * mm, bottomMargin=42 * mm, title="Offer acceptance certificate").build(
        story, onFirstPage=decorate, onLaterPages=decorate)
    return buf.getvalue()
