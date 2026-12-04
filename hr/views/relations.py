"""Rig Personnel > FS Relation Details: the family members of an FS employee (legacy page frmFs_Relation_Dtl, table Fs_Relation_Dtl).

One row per person: name, relation, gender, birth details and (optionally) a passport. The rules are the legacy page's and the document's:
the date of birth is before today; a passport is all-or-nothing (number, date, country, location and valid-till come together); the passport date is before today
and after the date of birth; valid-till is after the passport date; the number is letters and digits; gender is M or F; ECNR is Y or N. The employee of a row
cannot be changed. A person sees only the employees of the FS categories mapped to them, as on the other joiner pages.
"""

import re
from datetime import date

from rest_framework import serializers
from rest_framework.response import Response

from core.masters_views import BaseMasterViewSet, _join_names
from core.models import MstFsEmployee
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.models import FsRelationDtl

ENTITY_KEY = "hr.fs_relation_dtl"
PASSPORT_PARTS = (
    ("fs_rel_pp_no", "Enter the passport number."),
    ("fs_rel_pp_dt", "Enter the passport date."),
    ("fs_rel_pp_country", "Select the passport country."),
    ("fs_rel_pp_place", "Enter the passport location."),
    ("fs_rel_pp_valid_till", "Enter the date the passport is valid until."),
)


class FsRelationDtlSerializer(serializers.ModelSerializer):
    fs_emp_name = serializers.SerializerMethodField()
    fs_emp_staff_id = serializers.IntegerField(source="fs_emp.fs_emp_staff_id", read_only=True)
    rank_name = serializers.CharField(source="fs_emp.rank.rank_name", read_only=True)
    relation_name = serializers.CharField(source="relation.relation", read_only=True)
    fs_rel_country_name = serializers.CharField(source="fs_rel_country.country_name", read_only=True, default="")
    fs_rel_pp_country_name = serializers.CharField(source="fs_rel_pp_country.country_name", read_only=True, default="")
    fs_rel_pp_place_name = serializers.CharField(source="fs_rel_pp_place.location_name", read_only=True, default="")

    class Meta:
        model = FsRelationDtl
        fields = "__all__"
        read_only_fields = ["cr_user_id", "cr_dt", "mod_user_id", "mod_dt"]

    def get_fs_emp_name(self, obj):
        return str(obj.fs_emp)

    def validate(self, attrs):
        creating = self.instance is None
        inst = self.instance

        def value(name):
            if name in attrs:
                return attrs[name]
            return getattr(inst, name, None) if inst is not None else None

        if not creating and "fs_emp" in attrs and attrs["fs_emp"] != inst.fs_emp:
            raise serializers.ValidationError({"fs_emp": "The employee can't be changed. Add the person under the other employee instead."})
        request = self.context.get("request")
        if creating and request is not None:
            allowed = allowed_category_ids(request)
            if allowed is not None and attrs["fs_emp"].fs_category_id not in allowed:
                raise serializers.ValidationError({"fs_emp": "You can't add relations for this employee."})

        errors = {}
        if "fs_relation_name" in attrs and not (attrs["fs_relation_name"] or "").strip():
            errors["fs_relation_name"] = "Enter a name."
        elif "fs_relation_name" in attrs:
            attrs["fs_relation_name"] = " ".join(attrs["fs_relation_name"].split())
        if creating or "gender" in attrs:
            if value("gender") not in ("M", "F"):
                errors["gender"] = "Select a gender."
        if creating or "fs_rel_pp_ecnr" in attrs:
            ecnr = value("fs_rel_pp_ecnr")
            if not ecnr:
                errors["fs_rel_pp_ecnr"] = "Enter the PP ECNR status."
            elif ecnr not in ("Y", "N"):
                errors["fs_rel_pp_ecnr"] = "PP ECNR must be Y or N."

        today = date.today()
        dob, pp_dt, valid_till = value("fs_rel_dob"), value("fs_rel_pp_dt"), value("fs_rel_pp_valid_till")
        if dob and dob >= today:
            errors["fs_rel_dob"] = "The date of birth must be earlier than today."

        number = (value("fs_rel_pp_no") or "").strip()
        if "fs_rel_pp_no" in attrs:
            attrs["fs_rel_pp_no"] = number.upper() or None
        if number and not re.fullmatch(r"[A-Za-z0-9]+", number):
            errors["fs_rel_pp_no"] = "The passport number can only have letters and numbers."
        if any(value(name) not in (None, "") for name, _msg in PASSPORT_PARTS):
            for name, message in PASSPORT_PARTS:
                if value(name) in (None, "") and name not in errors:
                    errors[name] = message
        if pp_dt and "fs_rel_pp_dt" not in errors:
            if pp_dt >= today:
                errors["fs_rel_pp_dt"] = "The passport date must be earlier than today."
            elif dob and pp_dt <= dob and "fs_rel_dob" not in errors:
                errors["fs_rel_pp_dt"] = "The passport date must be later than the date of birth."
        if valid_till and pp_dt and "fs_rel_pp_valid_till" not in errors and "fs_rel_pp_dt" not in errors and valid_till <= pp_dt:
            errors["fs_rel_pp_valid_till"] = "The valid-until date must be later than the passport date."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class FsRelationDtlViewSet(BaseMasterViewSet):
    queryset = FsRelationDtl.objects.select_related("fs_emp", "fs_emp__rank", "relation", "fs_rel_country", "fs_rel_pp_country", "fs_rel_pp_place").all()
    serializer_class = FsRelationDtlSerializer
    entity_key = ENTITY_KEY
    permission_classes = [HasMenuPermission]
    lookup = False  # family details are private to the page's holders
    name_field = "fs_relation_name"
    filterable_fields = ["relation", "gender", "fs_emp"]
    search_fields = ["fs_relation_name", "fs_emp__fs_emp_fname", "fs_emp__fs_emp_lname", "relation__relation"]
    _fs_name = (("fs_emp__fs_emp_fname", "fs_emp__fs_emp_mname", "fs_emp__fs_emp_lname"), _join_names)
    export_computed = {"fs_emp_name": _fs_name}
    export_slim = False

    def get_queryset(self):
        qs = self._apply_filterable_fields(self.queryset)
        allowed = allowed_category_ids(self.request)
        if allowed is not None:
            qs = qs.filter(fs_emp__fs_category_id__in=allowed)
        if self.request.query_params.get("ordering") == "-name":
            return qs.order_by("-fs_emp__fs_emp_lname", "-fs_emp__fs_emp_fname", "-fs_relation_id")
        return qs.order_by("fs_emp__fs_emp_lname", "fs_emp__fs_emp_fname", "fs_relation_id")

    def label_for(self, instance):
        return f"{instance.fs_emp} - {instance.fs_relation_name}"
