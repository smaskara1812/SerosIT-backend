"""Rig Personnel > FS Certificates: the certificates held by an FS employee (legacy page frmFs_Certificates, table Fs_Certificates).

Rules (legacy page and document): employee, certificate, certificate date and valid-till are required; the date is not in the future and valid-till is later than
it; the number is letters, digits, / and - (kept in capitals); employee + certificate + number is unique. Only the Well Control Certificate (id 60) has a level
(IWCF Driller / Drilling Supervisory) and an institute (from the institutes of the chosen location). Once saved, the employee, certificate, level, number and date are
locked; valid-till can only move later (a renewal) and then the stored file is marked out of date until a new one is uploaded; a certificate that is not active must
have expired, and its valid-till and file are frozen. The file (pdf / jpg / png, 5 MB) is stored under media/fs_certificates and opened through the page's own right.
A person sees only the employees of the FS categories mapped to them.
"""

import re
from datetime import date, timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from core import audit as _audit
from core.masters_views import BaseMasterViewSet, _join_names
from core.media_uploads import media_url, next_sequence, save_media_file
from core.models import MstCertInstitute
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.certificate_rules import deactivate_expired_older
from hr.models import FsCertificates

ENTITY_KEY = "hr.fs_certificates"
WELL_CONTROL = 60
LEVELS = ("IWCF - Driller Certificate", "IWCF - Drilling Supervisory Certificate")
FILE_FOLDER = "fs_certificates"
FILE_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png")
FILE_MAX_MB = 5
NUMBER_RE = re.compile(r"[A-Za-z0-9/\-]+")
LOCKED_ON_EDIT = (
    ("fs_emp", "The employee can't be changed. Add the certificate under the other employee instead."),
    ("cert", "The certificate can't be changed."),
    ("cert_level", "The level can't be changed."),
    ("fs_cert_no", "The certificate number can't be changed."),
    ("fs_cert_dt", "The certificate date can't be changed."),
)


def has_file(path):
    return bool(path) and path.startswith(FILE_FOLDER + "/")


class FsCertificatesSerializer(serializers.ModelSerializer):
    fs_emp_name = serializers.SerializerMethodField()
    fs_emp_staff_id = serializers.IntegerField(source="fs_emp.fs_emp_staff_id", read_only=True)
    rank_name = serializers.CharField(source="fs_emp.rank.rank_name", read_only=True)
    cert_name = serializers.CharField(source="cert.cert_name", read_only=True)
    location_name = serializers.CharField(source="location.location_name", read_only=True, default="")
    institute_name = serializers.SerializerMethodField()
    file_url = serializers.SerializerMethodField()
    file_state = serializers.SerializerMethodField()

    class Meta:
        model = FsCertificates
        fields = "__all__"
        read_only_fields = ["fs_cert_path", "fs_cert_file_stale", "cert_institute", "cr_user_id", "cr_dt", "mod_user_id", "mod_dt"]
        extra_kwargs = {"fs_cert_active": {"required": False}}
        validators = []  # the uniqueness message below is plainer than the default

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data["fs_cert_active"] = "Y" if instance.fs_cert_active == "Y" else "N"  # blank (old data) reads as No
        return data

    def get_fs_emp_name(self, obj):
        return str(obj.fs_emp)

    def get_institute_name(self, obj):
        return obj.institute.cert_institute_name if obj.institute_id else (obj.cert_institute or "")

    def get_file_url(self, obj):
        return media_url(self.context.get("request"), obj.fs_cert_path) if has_file(obj.fs_cert_path) else None

    def get_file_state(self, obj):
        """none = no file, current, stale = out of date (the valid-till changed after it was stored)."""
        if not has_file(obj.fs_cert_path):
            return "none"
        return "stale" if obj.fs_cert_file_stale == "Y" else "current"

    def validate(self, attrs):
        inst = self.instance
        creating = inst is None

        def value(name):
            if name in attrs:
                return attrs[name]
            return getattr(inst, name, None) if inst is not None else None

        errors = {}
        request = self.context.get("request")
        if not creating:
            for name, message in LOCKED_ON_EDIT:
                if name in attrs:
                    new, old = attrs[name], getattr(inst, name)
                    if name == "fs_cert_no":
                        new = (new or "").strip().upper() or None
                    new = new if new != "" else None
                    if old not in (None, "") and new != old:  # a value the old system left empty may still be filled in once
                        errors[name] = message
        elif request is not None:
            allowed = allowed_category_ids(request)
            if allowed is not None and attrs["fs_emp"].fs_category_id not in allowed:
                errors["fs_emp"] = "You can't add certificates for this employee."

        today = date.today()
        number = (value("fs_cert_no") or "").strip()
        if "fs_cert_no" in attrs:
            attrs["fs_cert_no"] = number.upper() or None
        if number and not NUMBER_RE.fullmatch(number):
            errors["fs_cert_no"] = "The certificate number can only have letters, numbers, / and -."
        cert_dt, valid_till = value("fs_cert_dt"), value("fs_cert_valid_till")
        if not cert_dt:
            errors["fs_cert_dt"] = "Enter the certificate date."
        elif cert_dt > today and "fs_cert_dt" not in errors:
            errors["fs_cert_dt"] = "The certificate date can't be later than today."
        if not valid_till:
            errors["fs_cert_valid_till"] = "Enter the date the certificate is valid until."
        elif cert_dt and valid_till <= cert_dt:
            errors["fs_cert_valid_till"] = "The valid-until date must be later than the certificate date."
        elif not creating and inst.fs_cert_valid_till and valid_till != inst.fs_cert_valid_till and valid_till <= inst.fs_cert_valid_till:
            errors["fs_cert_valid_till"] = f"The valid-until date must be later than the previous one ({inst.fs_cert_valid_till:%d/%m/%Y})."

        active = value("fs_cert_active") or "Y"
        if active not in ("Y", "N"):
            errors["fs_cert_active"] = "Choose Yes or No."
        elif creating:
            attrs["fs_cert_active"] = active
        elif active == "N" and valid_till and valid_till >= today and "fs_cert_valid_till" not in errors:
            errors["fs_cert_active"] = "A certificate can only be made inactive after it has expired."
        if not creating and inst.fs_cert_active != "Y" and active != "Y" and valid_till != inst.fs_cert_valid_till:  # reactivate first, or in the same save
            errors["fs_cert_valid_till"] = "The valid-until date of an inactive certificate can't be changed."
        if not creating and inst.fs_cert_valid_till is None and "fs_cert_active" in attrs and attrs["fs_cert_active"] != ("Y" if inst.fs_cert_active == "Y" else "N"):
            errors["fs_cert_active"] = "Enter the valid-until date before changing Active."

        cert = value("cert")
        if cert is not None and cert.pk == WELL_CONTROL:
            level = value("cert_level")
            if not level:
                errors["cert_level"] = "Select the level."
            elif level not in LEVELS:
                errors["cert_level"] = "Select one of the listed levels."
            location, institute = value("location"), value("institute")
            if location is not None:
                options = list(MstCertInstitute.objects.filter(location=location)[:2])
                if not options:
                    errors["institute"] = "There is no institute for this location. Add one under Masters first."
                elif institute is None and len(options) == 1:
                    attrs["institute"] = institute = options[0]
                elif institute is None:
                    errors["institute"] = "Select the institute."
            if institute is not None and location is not None and institute.location_id != location.pk:
                errors["institute"] = "This institute is not in the chosen location."
            attrs["cert_institute"] = institute.cert_institute_name if institute is not None else None
        else:
            attrs.update({"cert_level": None, "institute": None, "cert_institute": None})

        if "fs_cert_no" not in errors and number and not errors.get("fs_emp") and (creating or "cert" in attrs or "fs_cert_no" in attrs):
            emp, cert_obj = value("fs_emp"), value("cert")
            clash = FsCertificates.objects.filter(fs_emp=emp, cert=cert_obj, fs_cert_no=number.upper())
            if inst is not None:
                clash = clash.exclude(pk=inst.pk)
            if clash.exists():
                errors["fs_cert_no"] = "This employee already has this certificate with the same number."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class FsCertificatesViewSet(BaseMasterViewSet):
    queryset = FsCertificates.objects.select_related("fs_emp", "fs_emp__rank", "cert", "location", "institute").all()
    serializer_class = FsCertificatesSerializer
    entity_key = ENTITY_KEY
    permission_classes = [HasMenuPermission]
    action_perm_overrides = {"upload_file": ("add", "edit")}
    lookup = False  # certificates are private to the page's holders
    name_field = "fs_cert_no"
    filterable_fields = ["cert", "fs_emp"]
    search_fields = ["fs_emp__fs_emp_fname", "fs_emp__fs_emp_lname", "cert__cert_name", "fs_cert_no"]
    _fs_name = (("fs_emp__fs_emp_fname", "fs_emp__fs_emp_mname", "fs_emp__fs_emp_lname"), _join_names)
    export_computed = {"fs_emp_name": _fs_name}
    export_slim = False

    def get_queryset(self):
        qs = self._apply_filterable_fields(self.queryset)
        params = self.request.query_params
        allowed = allowed_category_ids(self.request)
        if allowed is not None:
            qs = qs.filter(fs_emp__fs_category_id__in=allowed)
        if params.get("active") == "Y":
            qs = qs.filter(fs_cert_active="Y")
        elif params.get("active") == "N":
            qs = qs.exclude(fs_cert_active="Y")  # the legacy data also holds blank here, which means No
        today = date.today()
        validity = params.get("validity")
        if validity == "expired":
            qs = qs.filter(fs_cert_valid_till__lt=today)
        elif validity == "soon":
            qs = qs.filter(fs_cert_valid_till__gte=today, fs_cert_valid_till__lte=today + timedelta(days=90))
        elif validity == "valid":
            qs = qs.filter(fs_cert_valid_till__gte=today)
        if params.get("file") == "missing":
            qs = qs.filter(Q(fs_cert_file_stale="Y") | ~Q(fs_cert_path__startswith=FILE_FOLDER + "/"))
        if params.get("ordering") == "-name":
            return qs.order_by("-fs_emp__fs_emp_lname", "-fs_emp__fs_emp_fname", "-fs_certificate_id")
        return qs.order_by("fs_emp__fs_emp_lname", "fs_emp__fs_emp_fname", "cert__cert_name", "-fs_cert_valid_till")

    def label_for(self, instance):
        return f"{instance.fs_emp} - {instance.cert.cert_name}"

    def perform_create(self, serializer):
        serializer.save(fs_cert_path="", fs_cert_file_stale="N", cr_user_id=self._current_user_id(self.request) or 1, cr_dt=timezone.now())
        instance = serializer.instance
        deactivate_expired_older(instance.fs_emp_id, instance.cert_id, instance.pk)  # legacy trigger TRG_FS_CERTIFICATES_INS_NEW_REC
        _audit.record_action(self.request, "create", self.entity_key, instance.pk, self.label_for(instance),
                             {k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")} or None, target=instance)

    def perform_update(self, serializer):
        old = self._snapshot(serializer.instance)
        extra = {}
        if (has_file(serializer.instance.fs_cert_path) and serializer.instance.fs_cert_valid_till != serializer.validated_data.get("fs_cert_valid_till", serializer.instance.fs_cert_valid_till)):
            extra["fs_cert_file_stale"] = "Y"  # the file was for the old validity: it needs replacing
        instance = serializer.save(mod_user_id=self._current_user_id(self.request), mod_dt=timezone.now(), **extra)
        _audit.record_action(self.request, "update", self.entity_key, instance.pk, self.label_for(instance), self._diff(old, self._snapshot(instance)) or None, target=instance)

    @action(detail=True, methods=["post"], url_path="file")
    def upload_file(self, request, pk=None):
        """Stores the certificate file (replacing the one shown; the old file stays on disk). Refused for an inactive certificate."""
        instance = self.get_object()
        if instance.fs_cert_active != "Y":
            return Response({"error": "The file of an inactive certificate can't be changed."}, status=400)
        f = request.FILES.get("file")
        if not f:
            return Response({"error": "file is required"}, status=400)
        seq = next_sequence(FILE_FOLDER, instance.pk)
        new, error = save_media_file(f, FILE_FOLDER, f"{instance.pk}_{seq}", allowed_extensions=FILE_EXTENSIONS, max_size_mb=FILE_MAX_MB)
        if error:
            return Response({"error": error}, status=400)
        old = instance.fs_cert_path or ""
        with transaction.atomic():
            instance.fs_cert_path, instance.fs_cert_file_stale = new, "N"
            instance.mod_user_id, instance.mod_dt = self._current_user_id(request), timezone.now()
            instance.save(update_fields=["fs_cert_path", "fs_cert_file_stale", "mod_user_id", "mod_dt"])
            _audit.record_action(request, "update", self.entity_key, instance.pk, self.label_for(instance), {"fs_cert_path": {"old": old or None, "new": new}}, target=instance)
        return Response(self.get_serializer(instance).data)
