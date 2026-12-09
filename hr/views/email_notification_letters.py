"""Rig Personnel > Email Notification Letter (legacy page rfrmEmail_Notification_Letter, table Email_Notification_Letter, alert 246).

HR writes a letter to an employee on a rig (a stock letter by type, edited), prints it as a PDF on the company letterhead and mails it to the employee's personal
address. The PDF is in hr/email_notification_letter_pdf.py, the mail in hr/email_notification_letter_mail.py.
Rules (legacy page, kept): employee, date, type, subject and text are required; the date is not in the future; the employee has a personal e-mail address (without one
the mail could not go); the employee, rig, rank and type are fixed once saved; the subject is at most 100 characters.
Decided 9 Dec 2026: the rig and rank are those of the employee when the letter is first saved (the employee must be on a rig); subject and text stay editable after
the mail was sent, the letter then shows "changed after it was sent" until it is sent again; Delete is allowed only for a letter that was never sent.
A person sees only the employees of the FS categories mapped to them. Printing needs Export; sending needs Add or Edit.
"""

from datetime import date

from django.http import HttpResponse
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from core import audit as _audit
from core.masters_views import BaseMasterViewSet, _join_names
from core.models import MstFsEmployee, MstUser
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr import email_notification_letter_mail as letter_mail
from hr import email_notification_letter_pdf as letter_pdf
from hr.models import EmailNotificationLetter

ENTITY_KEY = "hr.email_notification_letter"
SUBJECT_MAX = 100


def employee_card(emp):
    return {
        "fs_emp": emp.pk, "name": str(emp), "staff_id": emp.fs_emp_staff_id, "rank_name": emp.rank.rank_name if emp.rank_id else "",
        "rig_name": emp.rig.rig_name if emp.rig_id else "", "email": (emp.fs_emp_email_pers or "").strip(), "active": emp.fs_emp_active == "Y",
    }


class EmailNotificationLetterSerializer(serializers.ModelSerializer):
    fs_emp_name = serializers.SerializerMethodField()
    fs_emp_staff_id = serializers.IntegerField(source="fs_emp.fs_emp_staff_id", read_only=True)
    fs_emp_email_pers = serializers.CharField(source="fs_emp.fs_emp_email_pers", read_only=True)
    rank_name = serializers.CharField(source="rank.rank_name", read_only=True)
    rig_name = serializers.CharField(source="rig.rig_name", read_only=True)
    en_type_name = serializers.CharField(source="en_type.en_type_name", read_only=True)
    sent = serializers.SerializerMethodField()

    class Meta:
        model = EmailNotificationLetter
        fields = "__all__"
        read_only_fields = ["rig", "rank", "email_sent_dt", "email_sent_by_user_id", "changed_after_sent", "cr_user_id", "cr_dt", "mod_user_id", "mod_dt"]

    def get_fs_emp_name(self, obj):
        return str(obj.fs_emp)

    def get_sent(self, obj):
        return "changed" if obj.email_sent_dt and obj.changed_after_sent else ("sent" if obj.email_sent_dt else "draft")

    def validate(self, attrs):
        inst = self.instance
        errors = {}

        def value(name):
            return attrs[name] if name in attrs else (getattr(inst, name, None) if inst is not None else None)

        if inst is not None:
            for locked, why in (("fs_emp", "employee"), ("en_type", "type")):
                if locked in attrs and attrs[locked] != getattr(inst, locked):
                    errors[locked] = f"The {why} of a saved letter can't be changed. Add a new letter instead."
        else:
            emp = attrs["fs_emp"]
            request = self.context.get("request")
            allowed = allowed_category_ids(request) if request is not None else None
            if allowed is not None and emp.fs_category_id not in allowed:
                errors["fs_emp"] = "You can't write letters for this employee."
            elif not emp.rig_id:
                errors["fs_emp"] = "This employee is not on a rig, so the letter has no rig letterhead. Put the employee on a rig first."
            elif not (emp.fs_emp_email_pers or "").strip():
                errors["fs_emp"] = "This employee has no personal e-mail address. Add it on the employee record first."
            else:
                attrs["rig"], attrs["rank"] = emp.rig, emp.rank
        if "en_type_subject" in attrs:
            attrs["en_type_subject"] = " ".join((attrs["en_type_subject"] or "").split())
            if not attrs["en_type_subject"]:
                errors["en_type_subject"] = "Enter the subject."
            elif len(attrs["en_type_subject"]) > SUBJECT_MAX:
                errors["en_type_subject"] = f"The subject can be at most {SUBJECT_MAX} characters."
        if "en_type_description" in attrs:
            attrs["en_type_description"] = (attrs["en_type_description"] or "").strip()
            if not attrs["en_type_description"]:
                errors["en_type_description"] = "Enter the text of the letter."
        if value("en_letter_dt") and value("en_letter_dt") > date.today():
            errors["en_letter_dt"] = "The letter date can't be later than today."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs

    def update(self, instance, validated_data):
        if instance.email_sent_dt and any(k in validated_data and validated_data[k] != getattr(instance, k) for k in ("en_letter_dt", "en_type_subject", "en_type_description")):
            validated_data["changed_after_sent"] = True
        return super().update(instance, validated_data)


class EmailNotificationLetterViewSet(BaseMasterViewSet):
    queryset = EmailNotificationLetter.objects.select_related("fs_emp", "fs_emp__rank", "rig", "rank", "en_type").all()
    serializer_class = EmailNotificationLetterSerializer
    entity_key = ENTITY_KEY
    permission_classes = [HasMenuPermission]
    action_perm_overrides = {"pdf": "export", "send": ("add", "edit"), "employee": ("add", "edit"), "recipients": "view"}
    lookup = False  # personal letters are private to the page's holders
    name_field = "en_type_subject"
    filterable_fields = ["en_type", "rig", "fs_emp"]
    search_fields = ["fs_emp__fs_emp_fname", "fs_emp__fs_emp_lname", "en_type_subject", "rig__rig_name"]
    _fs_name = (("fs_emp__fs_emp_fname", "fs_emp__fs_emp_mname", "fs_emp__fs_emp_lname"), _join_names)
    export_computed = {"fs_emp_name": _fs_name}
    export_slim = False

    def get_queryset(self):
        qs = self._apply_filterable_fields(self.queryset)
        allowed = allowed_category_ids(self.request)
        if allowed is not None:
            qs = qs.filter(fs_emp__fs_category_id__in=allowed)
        p = self.request.query_params
        if p.get("sent") == "Y":
            qs = qs.filter(email_sent_dt__isnull=False)
        elif p.get("sent") == "N":
            qs = qs.filter(email_sent_dt__isnull=True)
        elif p.get("sent") == "C":
            qs = qs.filter(email_sent_dt__isnull=False, changed_after_sent=True)
        if p.get("date_from"):
            qs = qs.filter(en_letter_dt__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(en_letter_dt__lte=p["date_to"])
        return qs.order_by("-en_letter_dt", "-en_letter_id")

    def label_for(self, instance):
        return f"{instance.fs_emp} - {instance.en_type_subject}"

    def destroy(self, request, *args, **kwargs):
        if self.get_object().email_sent_dt:
            return Response({"detail": "This letter was mailed, so it is kept as a record and can't be deleted."}, status=400)
        return super().destroy(request, *args, **kwargs)

    # ── extras ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────

    @action(detail=False, methods=["get"], url_path="employee")
    def employee(self, request):
        """The employee's designation, staff code, rig and personal e-mail, for the form (?fs_emp=)."""
        allowed = allowed_category_ids(request)
        emp = MstFsEmployee.objects.filter(pk=request.query_params.get("fs_emp") or 0).select_related("rank", "rig").first()
        if emp is None or (allowed is not None and emp.fs_category_id not in allowed):
            return Response({"detail": "Choose an employee."}, status=404)
        return Response(employee_card(emp))

    def _sender(self, request):
        uid = self._current_user_id(request)
        return uid, (MstUser.objects.filter(user_id=uid).first() if uid else None)

    @action(detail=True, methods=["get"], url_path="recipients")
    def recipients(self, request, pk=None):
        """Who the mail would go to, for the confirmation before sending."""
        letter = self.get_object()
        _uid, sender = self._sender(request)
        return Response({**letter_mail.recipients(letter, sender), "problems": letter_mail.problems(letter), "sent_dt": letter.email_sent_dt})

    @action(detail=True, methods=["get"], url_path="pdf")
    def pdf(self, request, pk=None):
        letter = self.get_object()
        data = letter_pdf.render_pdf(letter)
        _audit.record_action(request, "export", self.entity_key, letter.pk, self.label_for(letter), None, target=letter, note="Printed as PDF")
        resp = HttpResponse(data, content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{letter_pdf.file_name(letter)}"'
        return resp

    @action(detail=True, methods=["post"], url_path="send")
    def send(self, request, pk=None):
        letter = self.get_object()
        uid, _sender = self._sender(request)
        was = letter.email_sent_dt
        ok, error, rec = letter_mail.send(letter, uid)
        if not ok:
            return Response({"detail": error}, status=400)
        _audit.record_action(request, "update", self.entity_key, letter.pk, self.label_for(letter),
                             {"email_sent_dt": {"old": was.isoformat() if was else None, "new": letter.email_sent_dt.isoformat()}}, target=letter, note="Mailed")
        return Response({**self.get_serializer(letter).data, "recipients": rec})
