"""Rig Personnel > FS Visa Details: the visas an FS employee holds (legacy page frmFs_Visa, table Fs_Visa).

Legacy only allowed Add and Delete; here the country, visa number, dates and location can also be corrected (the employee cannot be changed). Rules: the visa number
is letters and digits (up to 15); the location is optional (pick one or type one); the visa date is not in the future; valid-till is after the visa date; the same employee cannot hold the same visa number twice for
a country. A visa past its valid-till date is still kept as history. A person sees only the employees of the FS categories mapped to them.
"""

import re
from datetime import date, timedelta

from rest_framework import serializers

from core.masters_views import BaseMasterViewSet, _join_names
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.models import FsVisa

ENTITY_KEY = "hr.fs_visa"
SOON_DAYS = 90


def validity_state(valid_till, today=None):
    today = today or date.today()
    if valid_till < today:
        return "expired"
    return "soon" if valid_till <= today + timedelta(days=SOON_DAYS) else "valid"


class FsVisaSerializer(serializers.ModelSerializer):
    fs_emp_name = serializers.SerializerMethodField()
    fs_emp_staff_id = serializers.IntegerField(source="fs_emp.fs_emp_staff_id", read_only=True)
    rank_name = serializers.CharField(source="fs_emp.rank.rank_name", read_only=True)
    country_name = serializers.CharField(source="country.country_name", read_only=True)
    location_name = serializers.SerializerMethodField()
    validity = serializers.SerializerMethodField()

    class Meta:
        model = FsVisa
        fields = "__all__"
        read_only_fields = ["cr_user_id", "cr_dt", "mod_user_id", "mod_dt"]

    def get_fs_emp_name(self, obj):
        return str(obj.fs_emp)

    def get_location_name(self, obj):
        return obj.location.location_name if obj.location_id else (obj.location_other or "")

    def get_validity(self, obj):
        return validity_state(obj.fs_visa_valid_till)

    def validate(self, attrs):
        inst = self.instance
        creating = inst is None
        errors = {}

        def value(name):
            if name in attrs:
                return attrs[name]
            return getattr(inst, name, None) if inst is not None else None

        if not creating:
            if "fs_emp" in attrs and attrs["fs_emp"] != inst.fs_emp:
                errors["fs_emp"] = "The employee can't be changed. Add the visa under the other employee instead."
        else:
            request = self.context.get("request")
            if request is not None:
                allowed = allowed_category_ids(request)
                if allowed is not None and attrs["fs_emp"].fs_category_id not in allowed:
                    errors["fs_emp"] = "You can't add visas for this employee."

        if "fs_visa_no" in attrs:
            number = (attrs["fs_visa_no"] or "").strip().upper()
            if not number:
                errors["fs_visa_no"] = "Enter the visa number."
            elif not re.fullmatch(r"[A-Z0-9]+", number):
                errors["fs_visa_no"] = "The visa number can only have letters and numbers."
            attrs["fs_visa_no"] = number

        if "location_other" in attrs:
            attrs["location_other"] = " ".join((attrs["location_other"] or "").split()) or None
        if value("location") and (attrs.get("location_other") or (value("location_other") if "location_other" not in attrs else None)):
            errors["location_other"] = "Choose a location from the list or type one, not both."

        visa_dt, valid_till = value("fs_visa_dt"), value("fs_visa_valid_till")
        if visa_dt and visa_dt > date.today():
            errors["fs_visa_dt"] = "The visa date can't be later than today."
        if visa_dt and valid_till and "fs_visa_dt" not in errors and valid_till <= visa_dt:
            errors["fs_visa_valid_till"] = "The valid-until date must be later than the visa date."

        if not errors and ("fs_visa_no" in attrs or "country" in attrs or creating):
            clash = FsVisa.objects.filter(fs_emp=value("fs_emp"), country=value("country"), fs_visa_no=value("fs_visa_no"))
            if inst is not None:
                clash = clash.exclude(pk=inst.pk)
            if clash.exists():
                errors["fs_visa_no"] = "This employee already has this visa number for this country."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class FsVisaViewSet(BaseMasterViewSet):
    queryset = FsVisa.objects.select_related("fs_emp", "fs_emp__rank", "country", "location").all()
    serializer_class = FsVisaSerializer
    entity_key = ENTITY_KEY
    permission_classes = [HasMenuPermission]
    lookup = False  # visa details are private to the page's holders
    name_field = "fs_visa_no"
    filterable_fields = ["country", "location", "fs_emp"]
    search_fields = ["fs_emp__fs_emp_fname", "fs_emp__fs_emp_lname", "fs_visa_no", "country__country_name"]
    _fs_name = (("fs_emp__fs_emp_fname", "fs_emp__fs_emp_mname", "fs_emp__fs_emp_lname"), _join_names)
    export_computed = {"fs_emp_name": _fs_name}
    export_slim = False

    def get_queryset(self):
        qs = self._apply_filterable_fields(self.queryset)
        allowed = allowed_category_ids(self.request)
        if allowed is not None:
            qs = qs.filter(fs_emp__fs_category_id__in=allowed)
        today = date.today()
        validity = self.request.query_params.get("validity")
        if validity == "expired":
            qs = qs.filter(fs_visa_valid_till__lt=today)
        elif validity == "soon":
            qs = qs.filter(fs_visa_valid_till__gte=today, fs_visa_valid_till__lte=today + timedelta(days=SOON_DAYS))
        elif validity == "valid":
            qs = qs.filter(fs_visa_valid_till__gte=today)
        if self.request.query_params.get("ordering") == "-name":
            return qs.order_by("-fs_emp__fs_emp_lname", "-fs_emp__fs_emp_fname", "-fs_visa_id")
        return qs.order_by("fs_emp__fs_emp_lname", "fs_emp__fs_emp_fname", "-fs_visa_valid_till", "fs_visa_id")

    def label_for(self, instance):
        return f"{instance.fs_emp} - {instance.country.country_name} {instance.fs_visa_no}"
