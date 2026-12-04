"""Mailing an offer letter to the applicant (one letter, or many at once).

HR sends the letter from Print Offer Letter. The applicant gets ONE mail of his own with the letter attached and a link to read it and accept it on screen
(hr/offer_acceptance.py). Sending again (Resend) makes a new link and ends the old one. Bulk sending checks every selected letter first and sends each applicant his
own mail with his own link, never a shared mail. The mail goes through the designated sender like the other automatic mails (Email Log, mail redirect rules).
"""

from hr import offer_acceptance, offer_letter_pdf

MAIL_CONFIGURED = True
NOT_CONFIGURED = "Sending the offer letter by mail is not configured yet."
MAX_BULK = 200


class MailNotConfigured(Exception):
    pass


class MailFailed(Exception):
    pass


def mail_problems(letter):
    """Why this letter cannot be mailed (an empty list when it can): it must be printable, the applicant must have an e-mail address, and the offer must still be
    waiting for his answer."""
    out = list(offer_letter_pdf.problems_for(letter))
    if not (letter.fs_new_appl.fs_emp_email_pers or "").strip():
        out.append("The applicant has no e-mail address.")
    out.extend(offer_acceptance.send_problems(letter))
    return out


def send_offer_letter(letter, pdf_bytes, request, user_id=None):
    """Mails one applicant his offer letter (the PDF attached) with his signing link. Returns the acceptance row. Raises MailNotConfigured or MailFailed."""
    if not MAIL_CONFIGURED:
        raise MailNotConfigured(NOT_CONFIGURED)
    try:
        return offer_acceptance.issue_link(letter, user_id, request, pdf_bytes)
    except offer_acceptance.LinkMailFailed as exc:
        raise MailFailed(str(exc)) from exc
