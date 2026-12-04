"""Rig Personnel > New Joinee Workflow > Employee: turn an applicant who accepted the offer into an employee (status Joined).

The list shows applicants waiting to join (status Accepted) and, with a filter, the ones already made employees. Opening a waiting applicant gives the Employee form:
what will be copied, the pay that will be set up from the offer letter, and the few things HR confirms (joining and hire date, category, rank, type, rig, cost centre,
crew group, staff id, official e-mail). Saving runs hr/employee_transfer.py: one transaction, every starting row. Nothing else is edited here (the Employee master
under Masters keeps the full record). Who sees what: the page's own right (hr.fs_employees) plus the person's FS categories, as on the Applicants page.
"""

from django.db.models import Q
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from core.models import MstCostCentre, MstCrewGrp, MstEmpType, MstFsCategory, MstLocation, MstQualification, MstRank, MstRig
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids
from hr import employee_transfer as et
from hr.models import FsNewApplDtl
from hr.views import HrMasterViewSet

ENTITY_KEY = "hr.fs_employees"
DATE_FIELDS = ("fs_emp_doj", "hire_dt")


class EmployeeCandidateSerializer(serializers.ModelSerializer):
    """An applicant as the Employee page lists and opens it."""

    full_name = serializers.SerializerMethodField()
    status_label = serializers.SerializerMethodField()
    rank_name = serializers.SerializerMethodField()
    rig_name = serializers.SerializerMethodField()
    category_name = serializers.CharField(source="appl_fs_category.fs_category_name", read_only=True, default="")
    emp_type_name = serializers.CharField(source="appl_emp_type.emp_type_name", read_only=True, default="")
    offer_letter_dt = serializers.DateField(source="offer_letter.fs_offer_letter_dt", read_only=True, default=None)
    date_of_joining = serializers.DateField(source="offer_letter.fs_offer_letter_doj", read_only=True, default=None)
    salary_amt = serializers.IntegerField(source="offer_letter.salary_amt", read_only=True, default=None)
    prv_fs_emp_name = serializers.SerializerMethodField()

    class Meta:
        model = FsNewApplDtl
        fields = ["fs_new_appl_id", "fs_new_appl_no", "full_name", "fs_emp_dob", "gender", "fs_emp_mobile_no", "fs_emp_email_pers", "fs_new_appl_status", "status_label",
                  "rank_name", "rig_name", "category_name", "emp_type_name", "offer_letter_dt", "date_of_joining", "salary_amt", "fs_emp", "prv_fs_emp", "prv_fs_emp_name"]

    def get_full_name(self, obj):
        return str(obj)

    def get_status_label(self, obj):
        return "Joined" if obj.fs_new_appl_status == "J" or obj.fs_emp_id else "Waiting to join"

    def get_rank_name(self, obj):
        letter = getattr(obj, "offer_letter", None)
        return (letter.rank.rank_name if letter else obj.appl_rank.rank_name) or ""

    def get_rig_name(self, obj):
        letter = getattr(obj, "offer_letter", None)
        return letter.rig_site_mapping.rig.rig_name if letter else ""

    def get_prv_fs_emp_name(self, obj):
        return str(obj.prv_fs_emp) if obj.prv_fs_emp_id else ""


class EmployeeViewSet(HrMasterViewSet):
    queryset = FsNewApplDtl.objects.filter(fs_new_appl_status__in=["A", "J"], offer_letter__isnull=False).select_related(
        "appl_fs_category", "appl_emp_type", "appl_rank", "offer_letter", "offer_letter__rank", "offer_letter__rig_site_mapping__rig", "prv_fs_emp")
    serializer_class = EmployeeCandidateSerializer
    entity_key = ENTITY_KEY
    name_field = "fs_emp_lname"
    permission_classes = [HasMenuPermission]
    lookup = False
    http_method_names = ["get", "head", "options", "post"]  # nothing is edited here; the only write is the transfer
    search_fields = ["fs_emp_fname", "fs_emp_lname", "fs_emp_mobile_no", "fs_emp_email_pers"]
    action_perm_overrides = {"transfer": "add", "meta": "view", "plan": "view", "check": "view", "crew_groups": "view"}

    _ORDERINGS = {
        "doj": ("offer_letter__fs_offer_letter_doj", "fs_new_appl_id"), "-doj": ("-offer_letter__fs_offer_letter_doj", "-fs_new_appl_id"),
        "name": ("fs_emp_lname", "fs_emp_fname"), "-name": ("-fs_emp_lname", "-fs_emp_fname"),
    }

    def get_queryset(self):
        qs = self.queryset
        allowed = allowed_category_ids(self.request)
        if allowed is not None:
            qs = qs.filter(appl_fs_category_id__in=allowed)
        if self.action != "list":
            return qs
        p = self.request.query_params
        status = p.get("status", "A")
        # Some legacy applicants stayed "Accepted" after they were made employees; a link to an employee means joined.
        if status == "A":
            qs = qs.filter(fs_new_appl_status="A", fs_emp__isnull=True)
        elif status == "J":
            qs = qs.filter(Q(fs_new_appl_status="J") | Q(fs_emp__isnull=False))
        if p.get("rig", "").isdigit():
            qs = qs.filter(offer_letter__rig_site_mapping__rig_id=int(p["rig"]))
        return qs.order_by(*(self._ORDERINGS.get(p.get("ordering")) or self._ORDERINGS["doj"]))

    def create(self, request, *args, **kwargs):
        return Response({"error": "An employee is made from an applicant: open the applicant and save."}, status=405)

    def label_for(self, instance):
        return str(instance)

    # ── the form ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _opts(rig_id=None, doj=None):
        def pick(qs, idf, namef):
            return [{"value": getattr(o, idf), "label": getattr(o, namef)} for o in qs]

        return {
            "categories": pick(MstFsCategory.objects.order_by("fs_category_name"), "fs_category_id", "fs_category_name"),
            "ranks": pick(MstRank.objects.order_by("rank_name"), "rank_id", "rank_name"),
            "emp_types": pick(MstEmpType.objects.order_by("emp_type_name"), "emp_type_id", "emp_type_name"),
            "rigs": pick(MstRig.objects.order_by("rig_name"), "rig_id", "rig_name"),
            "cost_centres": pick(MstCostCentre.objects.filter(cost_centre_active="Y").order_by("cost_centre_name"), "cost_centre_id", "cost_centre_name"),
            "crew_groups": et.crew_group_options(rig_id, doj),
            "qualifications": pick(MstQualification.objects.order_by("qualification_name"), "qualification_id", "qualification_name"),
            "locations": pick(MstLocation.objects.order_by("location_name"), "location_id", "location_name"),
        }

    @staticmethod
    def _data(raw):
        """The request's values as the service wants them (dates parsed; blank -> None)."""
        from datetime import date

        out = {}
        for k in ("fs_category", "rank", "emp_type", "rig", "cost_centre", "crew_grp", "fs_emp_staff_id", "fs_emp_email_official", "fs_emp_temporary", "key_personnel", "skill_category", *et.EXPERIENCE_FLAGS):
            v = raw.get(k)
            out[k] = int(v) if k in ("fs_category", "rank", "emp_type", "rig", "cost_centre", "crew_grp") and str(v or "").isdigit() else (v or None)
        for k in DATE_FIELDS:
            try:
                out[k] = date.fromisoformat(str(raw.get(k) or "")) if raw.get(k) else None
            except ValueError:
                out[k] = None
        for k in ("qualifications", "prev_experience"):  # lists of rows; absent = not entered here
            out[k] = [r for r in raw[k] if isinstance(r, dict)] if isinstance(raw.get(k), list) else None
        out["confirm_ntbr"] = bool(raw.get("confirm_ntbr"))
        return out

    @action(detail=True, methods=["get"], url_path="plan")
    def plan(self, request, pk=None):
        """Everything the Employee form needs for one applicant: the defaults, what is wrong already, the pay to be set up, the register match, and the dropdowns."""
        appl = self.get_object()
        data = et.defaults_for(appl)
        letter = appl.offer_letter
        basic, earnings, total = et.pay_rows(letter)
        return Response({
            "applicant": self.get_serializer(appl).data,
            "defaults": {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in data.items()},
            "problems": et.problems_for(appl, data),
            "pay": {"basic": basic, "total": total, "currency": "USD" if "USD" in (appl.appl_emp_type.emp_type_name or "").upper() else "INR",
                    "earnings": [{"name": c.component.ed_name, "amount": c.amount, "counts": c.counts_in_total == "Y", "shown": c.show_in_letter == "Y"} for c in earnings]},
            "ntbr": [{**m, "dob": m["dob"].isoformat(), "confirmed_dt": m["confirmed_dt"].isoformat()} for m in et.ntbr_matches(appl.fs_emp_fname, appl.fs_emp_lname, appl.fs_emp_dob)],
            "rehire_of": str(appl.prv_fs_emp) if appl.prv_fs_emp_id else "",
            "options": self._opts(data.get("rig"), data.get("fs_emp_doj")),
        })

    @action(detail=True, methods=["post"], url_path="check")
    def check(self, request, pk=None):
        """The problems with the values on the form right now (the page calls this as the person types)."""
        return Response({"problems": et.problems_for(self.get_object(), self._data(request.data))})

    @action(detail=False, methods=["get"], url_path="crew-groups")
    def crew_groups(self, request):
        from datetime import date

        rig = request.query_params.get("rig", "")
        try:
            doj = date.fromisoformat(request.query_params.get("doj", ""))
        except ValueError:
            doj = None
        return Response({"crew_groups": et.crew_group_options(int(rig), doj) if rig.isdigit() else [], "cost_centre": et.default_cost_centre(int(rig)) if rig.isdigit() else None})

    @action(detail=False, methods=["get"], url_path="meta")
    def meta(self, request):
        return Response({"rigs": [{"value": r.rig_id, "label": r.rig_name} for r in MstRig.objects.order_by("rig_name")]})

    @action(detail=True, methods=["post"], url_path="transfer")
    def transfer(self, request, pk=None):
        """Makes the applicant an employee with the values sent. 400 with `problems` (and `ntbr` when the register needs a confirmation) if it cannot go ahead."""
        appl = self.get_object()
        try:
            emp = et.transfer(appl.pk, self._data(request.data), self._current_user_id(request) or 1, request)  # the built-in admin has no user record: 1, as the Masters pages do
        except et.TransferError as exc:
            return Response({"problems": exc.problems, "ntbr": [{**m, "dob": m["dob"].isoformat(), "confirmed_dt": m["confirmed_dt"].isoformat()} for m in exc.ntbr]}, status=400)
        appl = self.get_queryset().get(pk=appl.pk)
        return Response({"fs_emp_id": emp.pk, "name": str(emp), "applicant": self.get_serializer(appl).data})
