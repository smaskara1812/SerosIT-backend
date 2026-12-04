"""The public offer letter page: /api/public/offer/<step>/. No account, no JWT, nothing from the signed-in side of the system. The same rules as the candidate form
(hr/public_views.py): the link's token travels in the JSON body, calls after the code check also carry the signed form session, and nothing here can read or change any
row but the one acceptance link it was opened with. What the page may do is limited to: ask for a code, confirm it, read that one letter (a copy of what was mailed),
and accept or decline it. See hr/offer_acceptance.py for the whole flow and its limits."""

import logging

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from core.client_ip import client_ip
from hr import offer_acceptance as oa
from hr import onboarding as ob
from hr.models import FsOfferLetterAcceptance

log = logging.getLogger("hr.offer_acceptance")

INVALID = {"error": "This link isn't valid any more. Ask HR to send you a new one."}


class _IpThrottle(SimpleRateThrottle):
    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": client_ip(request)}


class FormThrottle(_IpThrottle):
    scope = "offer"
    rate = "240/min"


class CodeThrottle(_IpThrottle):
    scope = "offer_code"
    rate = "40/hour"


class _PublicView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [FormThrottle]
    parser_classes = [JSONParser]

    def row_any(self, request):
        """The acceptance link for the token in the request (open or not), or None."""
        token = request.data.get("token") if hasattr(request.data, "get") else None
        if not isinstance(token, str) or not 20 <= len(token) <= 200:
            return None
        return FsOfferLetterAcceptance.objects.select_related("offer_letter", "offer_letter__fs_new_appl", "offer_letter__rank").filter(token_hash=ob.hash_token(token), method="E").first()

    def row_for(self, request):
        row = self.row_any(request)
        return row if row and oa.is_open(row) and oa.letter_is_answerable(row.offer_letter) else None

    def session_for(self, request):
        """(row, None) for an open link with a valid form session, else (None, error response)."""
        row = self.row_for(request)
        if row is None:
            return None, Response(INVALID, status=404)
        if oa.read_session(row, request.data.get("session")) is None:
            return None, Response({"error": "session", "message": "Please check your code again to carry on."}, status=401)
        return row, None


class Start(_PublicView):
    def post(self, request):
        row = self.row_any(request)
        if row is None:
            return Response(INVALID, status=404)
        if row.state != "S" or not oa.is_open(row) or not oa.letter_is_answerable(row.offer_letter):
            key, _ = oa.status_of(row)
            closed = {"signed": "accepted", "declined": "declined"}.get(key, "expired" if key == "expired" else "cancelled")
            if key == "sent" or key == "opened":  # the link is live but the letter cannot be answered any more (closed, revised ...)
                closed = "cancelled"
            return Response({"closed": closed})
        if not row.opened_dt:
            row.opened_dt = timezone.now()
            row.save(update_fields=["opened_dt"])
        return Response({"name": str(row.offer_letter.fs_new_appl), "email_masked": ob.mask_email(row.email_id), "expires_dt": row.expires_dt, "locked": row.locked})


class SendCode(_PublicView):
    throttle_classes = [FormThrottle, CodeThrottle]

    def post(self, request):
        row = self.row_for(request)
        if row is None:
            return Response(INVALID, status=404)
        if row.locked:
            return Response({"error": "locked", "message": "Too many wrong codes. Ask HR to send you a new link."}, status=403)
        now = timezone.now()
        if not row.otp_window_start or (now - row.otp_window_start).total_seconds() > 3600:
            row.otp_window_start, row.otp_sent_count = now, 0
        if row.otp_sent_count >= oa.OTP_SENDS_PER_HOUR:
            return Response({"error": "too_many", "message": "A code was sent a few times already. Please try again in an hour."}, status=429)
        code = ob.new_code()
        oa.set_code(row, code)
        row.otp_sent_count += 1
        row.otp_attempts = 0
        row.save(update_fields=["otp_hash", "otp_expires_dt", "otp_sent_count", "otp_window_start", "otp_attempts"])
        if not oa.send_code_mail(row, row.offer_letter, code):
            return Response({"error": "mail", "message": "We couldn't send the code. Please try again in a few minutes."}, status=502)
        return Response({"sent": True, "email_masked": ob.mask_email(row.email_id), "valid_minutes": oa.OTP_MINUTES})


class Verify(_PublicView):
    throttle_classes = [FormThrottle, CodeThrottle]

    def post(self, request):
        row = self.row_for(request)
        if row is None:
            return Response(INVALID, status=404)
        if row.locked:
            return Response({"error": "locked", "message": "Too many wrong codes. Ask HR to send you a new link."}, status=403)
        if not row.otp_hash:
            return Response({"error": "no_code", "message": "Ask for a code first."}, status=400)
        row.otp_attempts += 1
        if oa.code_matches(row, str(request.data.get("code") or "")):
            row.otp_hash, row.otp_expires_dt, row.otp_attempts = "", None, 0
            row.session_nonce = ob.new_nonce()
            row.verified_dt = row.verified_dt or timezone.now()
            row.save(update_fields=["otp_hash", "otp_expires_dt", "otp_attempts", "session_nonce", "verified_dt"])
            return Response({"session": oa.issue_session(row)})
        if row.otp_attempts >= oa.OTP_TRIES:
            row.locked, row.otp_hash = True, ""
            row.save(update_fields=["otp_attempts", "locked", "otp_hash"])
            return Response({"error": "locked", "message": "Too many wrong codes. Ask HR to send you a new link."}, status=403)
        row.save(update_fields=["otp_attempts"])
        left = oa.OTP_TRIES - row.otp_attempts
        return Response({"error": "wrong", "message": f"That code isn't right. {left} {'try' if left == 1 else 'tries'} left."}, status=400)


class Load(_PublicView):
    def post(self, request):
        row, err = self.session_for(request)
        if err:
            return err
        letter = row.offer_letter
        return Response({
            "name": str(letter.fs_new_appl), "designation": letter.rank.rank_name, "date_of_joining": letter.fs_offer_letter_doj, "expires_dt": row.expires_dt,
            "mitc_title": oa.MITC_TITLE, "mitc_version": row.mitc_version, "mitc_points": [ln.split(". ", 1)[1] if ". " in ln else ln for ln in row.mitc_text.splitlines() if ln.strip()],
        })


class LetterPdf(_PublicView):
    """The copy of the letter that was mailed, as a PDF (POST, so the token stays out of the address and the logs)."""

    def post(self, request):
        row, err = self.session_for(request)
        if err:
            return err
        data = oa.read_file(row.pdf_path)
        if data is None:
            return Response({"error": "The letter could not be opened. Ask HR to send it again."}, status=404)
        response = HttpResponse(data, content_type="application/pdf")
        response["Content-Disposition"] = 'inline; filename="Offer letter.pdf"'
        response["Cache-Control"] = "no-store"
        return response


class Accept(_PublicView):
    def post(self, request):
        row, err = self.session_for(request)
        if err:
            return err
        if request.data.get("agree") is not True:
            return Response({"error": "agree", "message": "Please tick the box to confirm you have read and accept the terms."}, status=400)
        name = oa.clean_typed_name(request.data.get("typed_name"))
        if not name:
            return Response({"error": "name", "message": "Type your full name (letters only)."}, status=400)
        png, problem = oa.clean_signature(request.data.get("signature"))
        if problem:
            return Response({"error": "signature", "message": problem}, status=400)
        row = oa.accept(row, request, name, png)
        return Response({"accepted": True, "response_dt": row.response_dt, "confirmation_sent": bool(getattr(row, "confirmation_sent", False))})


class Decline(_PublicView):
    def post(self, request):
        row, err = self.session_for(request)
        if err:
            return err
        oa.decline(row, request, request.data.get("reason"))
        return Response({"declined": True})


class Terms(_PublicView):
    """The current terms text, with no link: it is the same for everyone and not private. The page's preview for HR shows it."""

    def post(self, request):
        version, numbered = oa.current_terms()
        return Response({"mitc_title": oa.MITC_TITLE, "mitc_version": version, "mitc_points": [ln.split(". ", 1)[1] if ". " in ln else ln for ln in numbered.splitlines()]})
