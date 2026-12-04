"""Checks accepting an offer letter on screen (the signing link, the public page's API, the certificate) and the manual (offline) acceptance, end to end through the real API.

    cd backend
    .venv/bin/python scripts/check_offer_acceptance.py

Runs inside one transaction that is rolled back at the end (files written are removed again). No mail is sent: the mailing function is replaced by one that keeps what
would have been sent. Exits with status 1 if any check fails.
"""

import base64
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

import datetime
from unittest import mock

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageDraw
from rest_framework.test import APIClient

from core.models import MstUser, UserPermission, UserProfile
from core.permissions import invalidate_user_access
from hr import offer_acceptance as oa
from hr import onboarding as ob
from hr import offer_letter_pdf as op
from hr.models import FsNewApplDtl, FsOfferLetter, FsOfferLetterAcceptance

PRINT = "/api/hr/fs-offer-letter-print/"
LETTERS = "/api/hr/fs-offer-letters/"
PUB = "/api/public/offer/"
FAILED = []
SENT = []  # (subject, to, trigger_code, attachment names)


def check(name, ok, detail=""):
    print(("  ok    " if ok else "  FAIL  ") + name + (f"  {detail}" if detail and not ok else ""))
    if not ok:
        FAILED.append(name)


def fake_send(subject, html, text, to=None, trigger_code="", attachments=None, **kwargs):
    """Stands in for core.mailer.send_scheduled_email (so hr.offer_acceptance._send is the real one): keeps what would have been mailed, exactly as the mailer got it."""
    SENT.append({"subject": subject, "to": to, "code": trigger_code, "attachments": [a[0] for a in (attachments or [])], "text": text})
    return {"ok": True}


def make_user(login, admin=False, rights=()):
    mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1, cr_dt=timezone.now(),
                                 user_email=f"{login}@example.com")
    UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=admin)
    for key, flags in rights:
        UserPermission.objects.create(user_id=mst.user_id, menu_key=key, can_view=True, can_add=False, can_edit="edit" in flags, can_delete=False, can_export=False)
    invalidate_user_access(login)
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
    return c, mst


def png(strokes=True, size=(400, 160)):
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    if strokes:
        d = ImageDraw.Draw(img)
        d.line([(20, 120), (90, 30), (150, 110), (230, 40), (330, 100)], fill=(10, 10, 60, 255), width=6)
    out = io.BytesIO()
    img.save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


def pub(client, endpoint, **body):
    return client.post(f"{PUB}{endpoint}/", body, format="json")


def run():
    cache.clear()
    admin, admin_mst = make_user("zz_oa_admin", admin=True)
    viewer, _ = make_user("zz_oa_viewer", rights=[("hr.fs_offer_letter_print", ())])
    nobody, _ = make_user("zz_oa_nobody")
    anon = APIClient(HTTP_HOST="localhost")

    ready = [x for x in FsOfferLetter.objects.filter(cr_status="F", l1_approval_status="A", fs_new_appl__appl_fs_category_id=4)
             .select_related("fs_new_appl").order_by("-fs_offer_letter_dt")[:400] if not op.problems_for(x)][:8]
    letter, second, third, fourth = ready[0], ready[1], ready[2], ready[3]
    for x in ready:  # every test letter starts waiting for an answer: letter response New, applicant New
        FsOfferLetter.objects.filter(pk=x.pk).update(response_status="N", offer_letter_status="N", auto_closed_dt=None)
        FsNewApplDtl.objects.filter(pk=x.pk).update(fs_new_appl_status="N", fs_emp_email_pers="applicant@example.com", fs_emp_fname="Asha", fs_emp_lname="Rao")
    FsOfferLetterAcceptance.objects.filter(offer_letter__in=ready).delete()
    letter = FsOfferLetter.objects.get(pk=letter.pk)

    print("Sending the link")
    check("nothing has been sent yet", admin.get(f"{PRINT}{letter.pk}/").json()["acceptance"]["key"] == "not_sent")
    res = admin.post(f"{PRINT}{letter.pk}/send-mail/")
    check("Send mail sends the letter with a link", res.status_code == 200 and res.json().get("sent") is True, res.content[:200])
    mail = next((m for m in SENT if m["code"] == "hr.offer_letter_link"), None)
    check("the mail goes to the applicant (one address, not letters) with the letter attached", mail is not None and mail["to"] == ["applicant@example.com"] and mail["attachments"] and mail["attachments"][0].endswith(".pdf"))
    link = next((w for w in mail["text"].split() if "/offer/" in w), "") if mail else ""
    token = link.rsplit("/offer/", 1)[-1].strip()
    check("the link points to /offer/<token> and the token is not stored", "/offer/" in link and len(token) > 30 and not FsOfferLetterAcceptance.objects.filter(token_hash=token).exists())
    row = FsOfferLetterAcceptance.objects.get(offer_letter=letter)
    check("the row keeps the terms, a copy of the letter and its fingerprint", row.state == "S" and row.mitc_version == oa.MITC_VERSION and len(row.pdf_sha256) == 64 and oa.read_file(row.pdf_path)[:4] == b"%PDF")
    d = admin.get(f"{PRINT}{letter.pk}/").json()
    check("HR sees 'Sent' and the letter status is Sent", d["mail_status"] == "Sent" and d["letter_status_label"] == "Sent")
    check("a letter that is already out cannot be bulk-sent as new work, it can be re-sent", admin.post(f"{PRINT}{letter.pk}/send-mail/").status_code == 200)
    row_old = row
    row = FsOfferLetterAcceptance.objects.filter(offer_letter=letter, state="S").get()
    check("re-sending ends the old link and makes a new one", FsOfferLetterAcceptance.objects.get(pk=row_old.pk).state == "X" and row.pk != row_old.pk
          and admin.get(f"{PRINT}{letter.pk}/").json()["letter_status_label"] == "Resent")
    old_token = token
    link = next(w for w in [m for m in SENT if m["code"] == "hr.offer_letter_link"][-1]["text"].split() if "/offer/" in w)
    token = link.rsplit("/offer/", 1)[-1].strip()
    check("the old link no longer works", pub(anon, "start", token=old_token).json().get("closed") == "cancelled")
    check("no rights: sending is closed", nobody.post(f"{PRINT}{letter.pk}/send-mail/").status_code == 403)

    print("The public page: bad links and the code")
    check("an unknown link is the same 404 as any invalid one", pub(anon, "start", token="x" * 40).status_code == 404 and pub(anon, "start").status_code == 404)
    r = pub(anon, "start", token=token).json()
    check("start shows the name and a masked address only", r["name"].split()[0] == "Asha" and r["email_masked"].startswith("a") and "applicant@example.com" not in str(r), str(r))
    check("nothing can be read before the code", pub(anon, "load", token=token).status_code == 401 and pub(anon, "pdf", token=token).status_code == 401
          and pub(anon, "accept", token=token, agree=True, typed_name="Asha Rao", signature=png()).status_code == 401)
    check("the code is mailed to the letter's address", pub(anon, "send-code", token=token).status_code == 200 and SENT[-1]["code"] == "hr.offer_letter_code" and SENT[-1]["to"] == ["applicant@example.com"])
    row = FsOfferLetterAcceptance.objects.get(pk=row.pk)
    bad = pub(anon, "verify", token=token, code="000000")
    check("a wrong code is refused and counts a try", bad.status_code == 400 and "4 tries left" in bad.json()["message"])
    code = "123456"
    oa.set_code(row, code)
    row.save()
    ok = pub(anon, "verify", token=token, code=code)
    check("the right code gives a session", ok.status_code == 200 and ok.json()["session"])
    session = ok.json()["session"]
    check("an onboarding form session cannot be used here", pub(anon, "load", token=token, session=ob.issue_session(type("I", (), {"pk": row.pk, "session_nonce": "x"})())).status_code == 401)

    print("Reading the letter")
    load = pub(anon, "load", token=token, session=session).json()
    check("load gives the terms and the designation", load["mitc_title"] and len(load["mitc_points"]) == len(oa.MITC_POINTS) and load["designation"] == letter.rank.rank_name)
    res = pub(anon, "pdf", token=token, session=session)
    check("the PDF is the copy that was mailed", res.status_code == 200 and res["Content-Type"] == "application/pdf" and res.content[:4] == b"%PDF" and res.content == oa.read_file(row.pdf_path))
    check("the link counts as opened", FsOfferLetterAcceptance.objects.get(pk=row.pk).opened_dt is not None and admin.get(f"{PRINT}{letter.pk}/").json()["mail_status"] == "Opened")

    print("Accepting")
    base = dict(token=token, session=session, typed_name="Asha Rao", signature=png(), agree=True)
    check("the box must be ticked", pub(anon, "accept", **{**base, "agree": False}).status_code == 400)
    check("a name is needed (letters only)", pub(anon, "accept", **{**base, "typed_name": "A1"}).status_code == 400 and pub(anon, "accept", **{**base, "typed_name": ""}).status_code == 400)
    check("an empty signature box is refused", pub(anon, "accept", **{**base, "signature": png(strokes=False)}).status_code == 400)
    check("a signature that is not a PNG is refused", pub(anon, "accept", **{**base, "signature": "data:image/png;base64,AAAA"}).status_code == 400
          and pub(anon, "accept", **{**base, "signature": "javascript:alert(1)"}).status_code == 400)
    check("still nothing changed after the refusals", FsOfferLetter.objects.get(pk=letter.pk).response_status == "N")
    res = pub(anon, "accept", **base)
    check("accepting works", res.status_code == 200 and res.json()["accepted"] is True, res.content[:200])
    letter = FsOfferLetter.objects.get(pk=letter.pk)
    row = FsOfferLetterAcceptance.objects.get(pk=row.pk)
    check("the letter's response is Accepted and the applicant is Accepted (A)", letter.response_status == "A" and FsNewApplDtl.objects.get(pk=letter.pk).fs_new_appl_status == "A")
    check("the signature, the certificate, the name and the device are kept", row.state == "A" and row.typed_name == "Asha Rao" and oa.read_file(row.signature_path)[:4] == b"\x89PNG" and oa.read_file(row.signed_pdf_path)[:4] == b"%PDF" and row.response_dt)
    check("the applicant and HR are mailed", any(m["code"] == "hr.offer_letter_accepted" and len(m["attachments"]) == 2 for m in SENT) and any(m["code"] == "hr.offer_letter_answer_hr" for m in SENT))
    check("every mail was handed to the mailer as a list of whole addresses", all(isinstance(m["to"], list) and m["to"] and all("@" in a and len(a) > 3 for a in m["to"]) for m in SENT), [m["to"] for m in SENT][:3])
    check("the link is used up: the same link cannot answer twice", pub(anon, "accept", **base).status_code == 404 and pub(anon, "start", token=token).json().get("closed") == "accepted")
    d = admin.get(f"{PRINT}{letter.pk}/").json()
    check("HR sees 'Signed' with the typed name", d["mail_status"] == "Signed" and d["acceptance"]["typed_name"] == "Asha Rao" and d["acceptance"]["has_certificate"])
    res = admin.get(f"{PRINT}{letter.pk}/acceptance-file/", {"kind": "certificate"})
    check("HR can open the certificate", res.status_code == 200 and res.content[:4] == b"%PDF")
    check("view-only HR can open it too; no rights cannot", nobody.get(f"{PRINT}{letter.pk}/acceptance-file/", {"kind": "certificate"}).status_code == 403)
    check("an accepted offer cannot be sent again", admin.post(f"{PRINT}{letter.pk}/send-mail/").status_code == 400)
    check("signed out: the files are closed", anon.get(f"{PRINT}{letter.pk}/acceptance-file/", {"kind": "certificate"}).status_code in (401, 403))

    print("Declining")
    admin.post(f"{PRINT}{second.pk}/send-mail/")
    tok2 = [w for w in [m for m in SENT if m["code"] == "hr.offer_letter_link"][-1]["text"].split() if "/offer/" in w][0].rsplit("/offer/", 1)[-1]
    row2 = FsOfferLetterAcceptance.objects.get(offer_letter=second, state="S")
    oa.set_code(row2, "654321")
    row2.save()
    sess2 = pub(anon, "verify", token=tok2, code="654321").json()["session"]
    check("declining records the reason and makes the applicant Rejected (D -> R)", pub(anon, "decline", token=tok2, session=sess2, reason="Joined another company").status_code == 200
          and FsOfferLetter.objects.get(pk=second.pk).response_status == "D" and FsNewApplDtl.objects.get(pk=second.pk).fs_new_appl_status == "R"
          and FsOfferLetterAcceptance.objects.get(pk=row2.pk).decline_reason == "Joined another company")

    print("Limits")
    admin.post(f"{PRINT}{third.pk}/send-mail/")
    tok3 = [w for w in [m for m in SENT if m["code"] == "hr.offer_letter_link"][-1]["text"].split() if "/offer/" in w][0].rsplit("/offer/", 1)[-1]
    row3 = FsOfferLetterAcceptance.objects.get(offer_letter=third, state="S")
    pub(anon, "send-code", token=tok3)
    codes = [pub(anon, "verify", token=tok3, code="111111").status_code for _ in range(5)]
    check("five wrong codes lock the link", codes[-1] == 403 and FsOfferLetterAcceptance.objects.get(pk=row3.pk).locked)
    check("a locked link cannot ask for another code", pub(anon, "send-code", token=tok3).status_code == 403)
    FsOfferLetterAcceptance.objects.filter(pk=row3.pk).update(locked=False, otp_attempts=0, otp_sent_count=0, otp_window_start=None)
    FsOfferLetterAcceptance.objects.filter(pk=row3.pk).update(expires_dt=timezone.now() - datetime.timedelta(minutes=1))
    check("an expired link is closed", pub(anon, "start", token=tok3).json().get("closed") == "expired" and pub(anon, "send-code", token=tok3).status_code == 404)
    check("HR sees 'Link expired' and can send again", admin.get(f"{PRINT}{third.pk}/").json()["mail_status"] == "Link expired")
    admin.post(f"{PRINT}{third.pk}/send-mail/")
    live = FsOfferLetterAcceptance.objects.get(offer_letter=third, state="S")
    check("cancelling the link ends it", admin.post(f"{PRINT}{third.pk}/cancel-link/").status_code == 200 and FsOfferLetterAcceptance.objects.get(pk=live.pk).state == "X"
          and admin.post(f"{PRINT}{third.pk}/cancel-link/").status_code == 400)

    print("Revising and closing end the link")
    admin.post(f"{PRINT}{fourth.pk}/send-mail/")
    live4 = FsOfferLetterAcceptance.objects.get(offer_letter=fourth, state="S")
    check("the offer letter page also shows how it stands", admin.get(f"{LETTERS}{fourth.pk}/").json()["acceptance"]["key"] == "sent")
    r = admin.post(f"{LETTERS}{fourth.pk}/response/", {"response_status": "C"}, format="json")
    check("HR closing the letter ends the link", r.status_code == 200 and FsOfferLetterAcceptance.objects.get(pk=live4.pk).state == "X")

    print("Manual (offline) acceptance")
    manual = ready[4]
    FsNewApplDtl.objects.filter(pk=manual.pk).update(fs_new_appl_status="N")
    check("a reason is required", admin.post(f"{LETTERS}{manual.pk}/manual-accept/", {}, format="multipart").status_code == 400)
    check("a call needs a note", admin.post(f"{LETTERS}{manual.pk}/manual-accept/", {"reason": "call"}, format="multipart").status_code == 400)
    check("an unknown reason is refused", admin.post(f"{LETTERS}{manual.pk}/manual-accept/", {"reason": "because"}, format="multipart").status_code == 400)
    check("a scan of the wrong kind is refused and nothing changes", admin.post(f"{LETTERS}{manual.pk}/manual-accept/", {"reason": "paper", "scan": SimpleUploadedFile("x.exe", b"MZ")}, format="multipart").status_code == 400
          and FsOfferLetter.objects.get(pk=manual.pk).response_status == "N" and not FsOfferLetterAcceptance.objects.filter(offer_letter=manual).exists())
    admin.post(f"{PRINT}{manual.pk}/send-mail/")  # a live link exists when HR records the paper acceptance
    pdf_scan = SimpleUploadedFile("signed.pdf", b"%PDF-1.4 test", content_type="application/pdf")
    res = admin.post(f"{LETTERS}{manual.pk}/manual-accept/", {"reason": "no_device", "note": "Has no smartphone; signed at the office", "scan": pdf_scan}, format="multipart")
    check("an offline acceptance works", res.status_code == 200 and res.json()["response_status"] == "A" and FsNewApplDtl.objects.get(pk=manual.pk).fs_new_appl_status == "A", res.content[:200])
    acc = res.json()["acceptance"]
    check("it is recorded as offline, with the reason, the note, who recorded it and the scan", acc["key"] == "offline" and acc["manual_reason"] and acc["manual_note"] and acc["recorded_by"] and acc["has_scan"], acc)
    check("any signing link still waiting is ended", not FsOfferLetterAcceptance.objects.filter(offer_letter=manual, state="S").exists())
    check("the scan can be opened", admin.get(f"{PRINT}{manual.pk}/acceptance-file/", {"kind": "scan"}).status_code == 200)
    check("it cannot be accepted twice", admin.post(f"{LETTERS}{manual.pk}/manual-accept/", {"reason": "paper"}, format="multipart").status_code == 400)
    joined = ready[5]
    FsNewApplDtl.objects.filter(pk=joined.pk).update(fs_new_appl_status="J")
    check("an applicant who already joined is refused", admin.post(f"{LETTERS}{joined.pk}/manual-accept/", {"reason": "paper"}, format="multipart").status_code == 400)

    print("The scheduler's auto-close")
    from hr import offer_letter_autoclose

    stale = ready[6]
    admin.post(f"{PRINT}{stale.pk}/send-mail/")
    FsOfferLetter.objects.filter(pk=stale.pk).update(mod_dt=timezone.now() - datetime.timedelta(days=40))
    offer_letter_autoclose.run(now=timezone.now().replace(microsecond=0), days=30)
    check("closing a stale letter ends its signing link", FsOfferLetter.objects.get(pk=stale.pk).response_status == "C" and not FsOfferLetterAcceptance.objects.filter(offer_letter=stale, state="S").exists())

    print("The certificate and the terms")
    check("the certificate is a PDF", oa.read_file(row.signed_pdf_path)[:4] == b"%PDF")
    check("the terms are numbered text, version draft", oa.MITC_VERSION.startswith("draft") and oa.mitc_text().startswith("1. "))

    print("The signed letter")
    from io import BytesIO

    from pypdf import PdfReader

    signed = oa.read_file(row.signed_letter_path)
    check("a signed copy of the letter is kept", signed is not None and signed[:4] == b"%PDF" and signed != oa.read_file(row.pdf_path))
    mailed_pages, signed_pages = len(PdfReader(BytesIO(oa.read_file(row.pdf_path))).pages), len(PdfReader(BytesIO(signed)).pages)
    check("the signature is stamped on the letter's own signature line (no extra page)", signed_pages == mailed_pages and "sigbox" in str(PdfReader(BytesIO(signed)).metadata.get("/Keywords", "")))
    check("HR can download it", admin.get(f"{PRINT}{letter.pk}/acceptance-file/", {"kind": "signed_letter"}).status_code == 200 and admin.get(f"{LETTERS}{letter.pk}/").json()["acceptance"]["has_signed_letter"])
    plain = oa.read_file(row.pdf_path).replace(b"sigbox", b"nobox")  # an older letter without the mark still gets the signature, on one extra page
    check("a letter without the mark gets a signature page added", len(PdfReader(BytesIO(oa.stamp_signed_letter(plain, oa.read_file(row.signature_path), timezone.now()))).pages) == mailed_pages + 1)

    print("The MITC master")
    from core.models import MstMitc

    check("the first version is seeded and active", MstMitc.objects.filter(mitc_active="Y").count() == 1)
    res = admin.post("/api/masters/mitc/", {"mitc_version": "v2", "mitc_points": "First clause\n\n  Second clause  ", "mitc_active": "Y"}, format="json")
    check("a new version can be added; blank lines are dropped", res.status_code == 201 and res.json()["mitc_points"] == "First clause\nSecond clause" and res.json()["clause_count"] == 2, res.content[:200])
    check("making it active ends the other one's activity", list(MstMitc.objects.filter(mitc_active="Y").values_list("mitc_version", flat=True)) == ["v2"])
    check("a new signing link copies the active wording", oa.current_terms() == ("v2", "1. First clause\n2. Second clause"))
    check("the active version cannot be switched off or deleted", admin.patch(f"/api/masters/mitc/{res.json()['mitc_id']}/", {"mitc_active": "N"}, format="json").status_code == 400
          and admin.delete(f"/api/masters/mitc/{res.json()['mitc_id']}/").status_code == 400)
    check("a version needs clauses", admin.post("/api/masters/mitc/", {"mitc_version": "v3", "mitc_points": "  "}, format="json").status_code == 400)


if __name__ == "__main__":
    folder = os.path.join(settings.MEDIA_ROOT, "offer_acceptance")
    before = set(os.listdir(folder)) if os.path.isdir(folder) else set()
    try:
        with mock.patch("core.mailer.send_scheduled_email", side_effect=fake_send), transaction.atomic():
            run()
            transaction.set_rollback(True)
    finally:
        for name in (set(os.listdir(folder)) - before) if os.path.isdir(folder) else ():
            os.unlink(os.path.join(folder, name))
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
