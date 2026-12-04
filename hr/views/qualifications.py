"""Rig Personnel > FS Employee Qualifications: the qualifications an FS employee holds (legacy page frmFs_Qualification, table Fs_Qualification).

An employee and a qualification are given once and then fixed (the same pair can't be added twice); the completion year (4 digits, not after this year), institute, location,
marks and remark can be changed later (the legacy page only let the remark change). A person sees only the employees of the FS categories mapped to them.
"""

import re
from datetime import date

from rest_framework import serializers

from core.masters_views import BaseMasterViewSet, _join_names
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.models import FsQualification

ENTITY_KEY = "hr.fs_qualification"
TEXT_FIELDS = ("institute_name", "remarks", "marks_obtained")


def clean_qualification(attrs, errors):
    """Tidies the text of one qualification row and checks the completion year (4 digits, not after this year). Shared by the page and Make employee."""
    for name in TEXT_FIELDS:
        if name in attrs:
            attrs[name] = " ".join((attrs[name] or "").split()) or None
    if "completion_year" in attrs:
        year = (attrs["completion_year"] or "").strip()
        if year and not re.fullmatch(r"\d{4}", year):
            errors["completion_year"] = "Enter the year as 4 digits, for example 2012."
        elif year and int(year) > date.today().year:
            errors["completion_year"] = "The completion year can't be later than this year."
        attrs["completion_year"] = year or None


class FsQualificationSerializer(serializers.ModelSerializer):
    fs_emp_name = serializers.SerializerMethodField()
    fs_emp_staff_id = serializers.IntegerField(source="fs_emp.fs_emp_staff_id", read_only=True)
    rank_name = serializers.CharField(source="fs_emp.rank.rank_name", read_only=True)
    qualification_name = serializers.CharField(source="qualification.qualification_name", read_only=True)
    qualification_abrv = serializers.CharField(source="qualification.qualification_abrv", read_only=True)
    qualification_type = serializers.CharField(source="qualification.qualification_type", read_only=True)
    location_name = serializers.CharField(source="location.location_name", read_only=True, default="")

    class Meta:
        model = FsQualification
        fields = "__all__"
        read_only_fields = ["cr_user_id", "cr_dt", "mod_user_id", "mod_dt"]

    def get_fs_emp_name(self, obj):
        return str(obj.fs_emp)

    def validate(self, attrs):
        inst = self.instance
        creating = inst is None
        errors = {}
        request = self.context.get("request")
        if not creating:
            if "fs_emp" in attrs and attrs["fs_emp"] != inst.fs_emp:
                errors["fs_emp"] = "The employee can't be changed. Add the qualification under the other employee instead."
            if "qualification" in attrs and attrs["qualification"] != inst.qualification:
                errors["qualification"] = "The qualification can't be changed. Add a new row for the other qualification."
        elif request is not None:
            allowed = allowed_category_ids(request)
            if allowed is not None and attrs["fs_emp"].fs_category_id not in allowed:
                errors["fs_emp"] = "You can't add qualifications for this employee."
        if creating and not errors and FsQualification.objects.filter(fs_emp=attrs["fs_emp"], qualification=attrs["qualification"]).exists():
            errors["qualification"] = "This employee already has this qualification."

        clean_qualification(attrs, errors)
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class FsQualificationViewSet(BaseMasterViewSet):
    queryset = FsQualification.objects.select_related("fs_emp", "fs_emp__rank", "qualification", "location").all()
    serializer_class = FsQualificationSerializer
    entity_key = ENTITY_KEY
    permission_classes = [HasMenuPermission]
    lookup = False  # an employee's education is private to the page's holders
    name_field = "qualification__qualification_name"
    filterable_fields = ["qualification", "fs_emp"]
    search_fields = ["fs_emp__fs_emp_fname", "fs_emp__fs_emp_lname", "qualification__qualification_name", "qualification__qualification_abrv", "institute_name"]
    _fs_name = (("fs_emp__fs_emp_fname", "fs_emp__fs_emp_mname", "fs_emp__fs_emp_lname"), _join_names)
    export_computed = {"fs_emp_name": _fs_name}
    export_slim = False

    def get_queryset(self):
        qs = self._apply_filterable_fields(self.queryset)
        allowed = allowed_category_ids(self.request)
        if allowed is not None:
            qs = qs.filter(fs_emp__fs_category_id__in=allowed)
        if self.request.query_params.get("ordering") == "-name":
            return qs.order_by("-fs_emp__fs_emp_lname", "-fs_emp__fs_emp_fname", "-fs_qualification_id")
        return qs.order_by("fs_emp__fs_emp_lname", "fs_emp__fs_emp_fname", "fs_qualification_id")

    def label_for(self, instance):
        return f"{instance.fs_emp} - {instance.qualification.qualification_name}"
