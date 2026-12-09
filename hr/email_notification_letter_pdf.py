"""The Email Notification Letter as a PDF (legacy Crystal report Email_Notification_Letter.rpt), drawn with ReportLab.

One A4 page on the letterhead of the company that owned the rig on the letter's date (core/company_branding.py: Header.jpg at the top, Footer.jpg at the bottom;
a company with no such images prints on plain paper). Then: the date at the right; Name, Employee ID, Designation, Rig; Subject; "Dear <first name>,"; the text.
The greeting is added only when the text does not already begin with "Dear" (a letter typed with its own greeting would otherwise have two).
"""

import os
from io import BytesIO
from xml.sax.saxutils import escape

from django.conf import settings
from reportlab.lib.enums import TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from core.company_branding import resolve_rig_company_branding
from core.pdf_reportlab import FONT, FONT_BOLD, register_fonts


def first_name(emp):
    return (emp.fs_emp_fname or emp.fs_emp_lname or "").strip().split(" ")[0]


def greeting(letter):
    """'Dear Prodyut,' or None when the text starts with its own greeting."""
    body = (letter.en_type_description or "").lstrip()
    return None if body[:4].lower() == "dear" else f"Dear {first_name(letter.fs_emp)},"


def _img(path):
    if not path:
        return None
    full = os.path.join(settings.MEDIA_ROOT, path)
    return full if os.path.isfile(full) else None


def _fit(path, max_w):
    w, h = ImageReader(path).getSize()
    return max_w, max_w * h / w


def render_pdf(letter):
    register_fonts()
    brand = resolve_rig_company_branding(letter.rig_id, letter.en_letter_dt)
    header, footer = _img(brand.get("header_path")), _img(brand.get("footer_path"))
    buf = BytesIO()
    page_w, page_h = A4
    top = (_fit(header, 62 * mm)[1] + 16 * mm) if header else 22 * mm
    bottom = (_fit(footer, page_w - 24 * mm)[1] + 10 * mm) if footer else 20 * mm
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=top, bottomMargin=bottom,
                            title=letter.en_type_subject, author="Seros-IS")

    def decorate(canvas, _doc):
        if header:
            w, h = _fit(header, 62 * mm)
            canvas.drawImage(header, page_w - 14 * mm - w, page_h - 8 * mm - h, width=w, height=h, mask="auto")
        if footer:
            w, h = _fit(footer, page_w - 24 * mm)
            canvas.drawImage(footer, 12 * mm, 4 * mm, width=w, height=h, mask="auto")

    base = ParagraphStyle("b", fontName=FONT, fontSize=9.5, leading=14.5)
    right = ParagraphStyle("r", parent=base, alignment=TA_RIGHT)
    body = ParagraphStyle("body", parent=base, alignment=TA_JUSTIFY, spaceAfter=9)
    emp = letter.fs_emp
    name = " ".join(p for p in (emp.fs_emp_fname, emp.fs_emp_mname, emp.fs_emp_lname) if p)

    def line(label, value):
        return Paragraph(f"<font name='{FONT_BOLD}'>{escape(label)} :</font> {escape(str(value or ''))}", base)

    story = [Paragraph(f"<font name='{FONT_BOLD}'>Date :</font> {letter.en_letter_dt:%d/%m/%Y}", right), Spacer(1, 9 * mm),
             line("Name", name), line("Employee ID", emp.fs_emp_staff_id), line("Designation", letter.rank.rank_name), line("Rig", letter.rig.rig_name),
             Spacer(1, 3 * mm), line("Subject", letter.en_type_subject), Spacer(1, 5 * mm)]
    g = greeting(letter)
    if g:
        story += [Paragraph(escape(g), base), Spacer(1, 3 * mm)]
    for para in (letter.en_type_description or "").replace("\r\n", "\n").split("\n\n"):
        if para.strip():
            story.append(Paragraph(escape(para.strip()).replace("\n", "<br/>"), body))
    doc.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buf.getvalue()


def file_name(letter):
    return f"Email_Notification_{letter.fs_emp.fs_emp_staff_id or letter.fs_emp_id}_{letter.en_letter_dt:%d%m%Y}.pdf"
