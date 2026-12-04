"""Rig Personnel > FS Previous Rig Experience: the work an FS employee did at other companies and rigs (legacy page frmFs_Prv_Rig_Ex, table Fs_Prv_Rig_Ex).

The period is entered in one of three formats and stored as dates: Date (as entered), Month/Year (first day of the From month, last day of the To month) and Year
(1 January of each year). Experience years and months are worked out from the dates (calendar months between them, as the legacy DATEDIFF) for Date and Month/Year, left
blank for Year, and typed (up to 25 years, 11 months) only when there are no dates. From and To come as a pair, both before today; To is after From (Date) or not
before it (Month/Year, Year); a Month period may run to the end of the current month. A new row goes to the end of the employee's list; "change order" swaps two rows; deleting a row renumbers the rest 1..n.
A person sees only the employees of the FS categories mapped to them.
"""

import calendar
from datetime import date

from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

from core import audit as _audit
from core.masters_views import BaseMasterViewSet, _join_names
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr.models import FsPrvRigEx

ENTITY_KEY = "hr.fs_prv_rig_exp"
FORMATS = ("D", "M", "Y")


def months_between(start, end):
    """Calendar months from start to end, counting month boundaries like SQL Server DATEDIFF(mm)."""
    return (end.year - start.year) * 12 + (end.month - start.month)


def clean_experience(value, attrs, errors, inst=None, today=None):
    """The rules for one previous-experience row, shared by the page and Make employee. `value(name)` gives the value now (new or kept), `attrs` holds what was sent and is
    filled with the tidied values, `errors` collects {field: sentence}; `inst` is the saved row when editing."""
    if "rig_company_name" in attrs:
        attrs["rig_company_name"] = " ".join((attrs["rig_company_name"] or "").split())
    if not value("rig_company_name"):
        errors["rig_company_name"] = "Enter the rig company."
    for name in ("rig_name", "rig_location"):
        if name in attrs:
            attrs[name] = " ".join((attrs[name] or "").split()) or None

    rig = value("rig")
    if rig is not None:  # a chosen rig brings its own name and subtype
        attrs["rig_name"], attrs["rig_subtype"] = rig.rig_name, rig.rig_subtype

    today = today or date.today()
    fmt, start, end = value("date_format") or None, value("from_dt"), value("to_dt")
    # an old row saved again with the period untouched keeps its dates and experience as they are (they were not all worked out the same way)
    unchanged = inst is not None and (fmt, start, end) == (inst.date_format, inst.from_dt, inst.to_dt)
    if unchanged:
        pass
    elif bool(start) != bool(end):
        errors["to_dt" if start else "from_dt"] = "Enter both the From and To dates."
    elif start and end:
        fmt = fmt or "D"
        if fmt not in FORMATS:
            errors["date_format"] = "Choose Date, Month/Year or Year."
        else:
            if fmt == "M":
                start, end = start.replace(day=1), end.replace(day=calendar.monthrange(end.year, end.month)[1])
                first_of_end, this_month = end.replace(day=1), today.replace(day=1)
                if start > this_month:  # the current month is allowed, the period runs to its month end
                    errors["from_dt"] = "The From month can't be after this month."
                elif first_of_end > this_month:
                    errors["to_dt"] = "The To month can't be after this month."
                elif first_of_end < start:
                    errors["to_dt"] = "The To month must not be before the From month."
            elif fmt == "Y":
                start, end = date(start.year, 1, 1), date(end.year, 1, 1)
                if start >= today:
                    errors["from_dt"] = "The From year must be before today."
                elif end >= today:
                    errors["to_dt"] = "The To year must be before today."
                elif end < start:
                    errors["to_dt"] = "The To year must not be before the From year."
            else:
                if start >= today:
                    errors["from_dt"] = "The From date must be before today."
                elif end >= today:
                    errors["to_dt"] = "The To date must be before today."
                elif end <= start:
                    errors["to_dt"] = "The To date must be later than the From date."
    else:
        fmt = None
    attrs["date_format"], attrs["from_dt"], attrs["to_dt"] = fmt, start or None, end or None

    years, months = value("exp_years"), value("exp_months")
    if unchanged and start:
        pass
    elif start and end and not errors.keys() & {"from_dt", "to_dt", "date_format"}:
        if fmt == "Y":
            years = months = None
        else:
            total = months_between(start, end)
            years, months = total // 12, total % 12
    elif not start:
        if years is None and months is None:
            errors["exp_years"] = "Enter the From and To dates, or the experience in years and months."
        if months is not None and not 0 <= months <= 11:
            errors["exp_months"] = "Months can't be more than 11."
        if years is not None and not 0 <= years <= 25:
            errors["exp_years"] = "Years can't be more than 25."
    attrs["exp_years"], attrs["exp_months"] = years, months


class FsPrvRigExSerializer(serializers.ModelSerializer):
    fs_emp_name = serializers.SerializerMethodField()
    fs_emp_staff_id = serializers.IntegerField(source="fs_emp.fs_emp_staff_id", read_only=True)
    rank_name = serializers.CharField(source="rank.rank_name", read_only=True)
    rig_label = serializers.CharField(source="rig.rig_name", read_only=True, default="")
    rig_subtype_name = serializers.CharField(source="rig_subtype.rig_subtype_name", read_only=True, default="")
    order_count = serializers.SerializerMethodField()

    class Meta:
        model = FsPrvRigEx
        fields = "__all__"
        read_only_fields = ["cr_user_id", "cr_dt", "mod_user_id", "mod_dt"]
        extra_kwargs = {"display_order": {"required": False}, "exp_years": {"required": False}, "exp_months": {"required": False}}

    def get_fs_emp_name(self, obj):
        return str(obj.fs_emp)

    def get_order_count(self, obj):
        return FsPrvRigEx.objects.filter(fs_emp_id=obj.fs_emp_id).count()

    def validate(self, attrs):
        inst = self.instance
        creating = inst is None

        def value(name):
            if name in attrs:
                return attrs[name]
            return getattr(inst, name, None) if inst is not None else None

        errors = {}
        request = self.context.get("request")
        if not creating and "fs_emp" in attrs and attrs["fs_emp"] != inst.fs_emp:
            errors["fs_emp"] = "The employee can't be changed. Add the experience under the other employee instead."
        elif creating and request is not None:
            allowed = allowed_category_ids(request)
            if allowed is not None and attrs["fs_emp"].fs_category_id not in allowed:
                errors["fs_emp"] = "You can't add experience for this employee."

        clean_experience(value, attrs, errors, inst)

        if not creating and "display_order" in attrs:
            count = FsPrvRigEx.objects.filter(fs_emp_id=inst.fs_emp_id).count()
            if not 1 <= attrs["display_order"] <= count:
                errors["display_order"] = f"Choose a position from 1 to {count}."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


class FsPrvRigExViewSet(BaseMasterViewSet):
    queryset = FsPrvRigEx.objects.select_related("fs_emp", "rank", "rig", "rig_subtype").all()
    serializer_class = FsPrvRigExSerializer
    entity_key = ENTITY_KEY
    permission_classes = [HasMenuPermission]
    lookup = False  # work history is private to the page's holders
    name_field = "rig_company_name"
    filterable_fields = ["rank", "fs_emp", "date_format"]
    search_fields = ["fs_emp__fs_emp_fname", "fs_emp__fs_emp_lname", "rig_company_name", "rig_name", "rank__rank_name"]
    _fs_name = (("fs_emp__fs_emp_fname", "fs_emp__fs_emp_mname", "fs_emp__fs_emp_lname"), _join_names)
    export_computed = {"fs_emp_name": _fs_name}
    export_slim = False

    def get_queryset(self):
        qs = self._apply_filterable_fields(self.queryset)
        allowed = allowed_category_ids(self.request)
        if allowed is not None:
            qs = qs.filter(fs_emp__fs_category_id__in=allowed)
        if self.request.query_params.get("ordering") == "-name":
            return qs.order_by("-fs_emp__fs_emp_lname", "-fs_emp__fs_emp_fname", "-fs_emp_id", "-display_order", "-pk")
        return qs.order_by("fs_emp__fs_emp_lname", "fs_emp__fs_emp_fname", "fs_emp_id", "display_order", "pk")

    def label_for(self, instance):
        return f"{instance.fs_emp} - {instance.rig_company_name}"

    def perform_create(self, serializer):
        emp = serializer.validated_data["fs_emp"]
        with transaction.atomic():
            last = FsPrvRigEx.objects.filter(fs_emp=emp).order_by("-display_order").values_list("display_order", flat=True).first() or 0
            serializer.save(display_order=last + 1, cr_user_id=self._current_user_id(self.request) or 1, cr_dt=timezone.now())
        instance = serializer.instance
        _audit.record_action(self.request, "create", self.entity_key, instance.pk, self.label_for(instance),
                             {k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")} or None, target=instance)

    def perform_update(self, serializer):
        old = self._snapshot(serializer.instance)
        new_order = serializer.validated_data.pop("display_order", None)
        with transaction.atomic():
            instance = serializer.save(mod_user_id=self._current_user_id(self.request), mod_dt=timezone.now())
            if new_order is not None and new_order != old.get("display_order"):
                other = FsPrvRigEx.objects.filter(fs_emp_id=instance.fs_emp_id, display_order=new_order).exclude(pk=instance.pk).first()
                if other is not None:
                    other.display_order = old.get("display_order")  # the two rows swap places
                    other.save(update_fields=["display_order"])
                instance.display_order = new_order
                instance.save(update_fields=["display_order"])
        _audit.record_action(self.request, "update", self.entity_key, instance.pk, self.label_for(instance), self._diff(old, self._snapshot(instance)) or None, target=instance)

    def destroy(self, request, *args, **kwargs):
        emp_id = self.get_object().fs_emp_id
        with transaction.atomic():
            response = super().destroy(request, *args, **kwargs)
            if response.status_code == 204:
                for n, row in enumerate(FsPrvRigEx.objects.filter(fs_emp_id=emp_id).order_by("display_order", "pk"), start=1):
                    if row.display_order != n:
                        FsPrvRigEx.objects.filter(pk=row.pk).update(display_order=n)  # the rest close up: 1..n again
        return response
