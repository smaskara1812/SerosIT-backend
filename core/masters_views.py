import itertools
import datetime
import os
import re
from decimal import Decimal

from django.conf import settings
from django.db.models import DateTimeField, Prefetch, ProtectedError, Q, Value
from django.db.models.functions import Cast, Coalesce
from django.http import HttpResponse, StreamingHttpResponse
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from . import export_safety
from . import audit as _audit
from .models import (
    AlertSenderDtl,
    DocToSignMapping,
    MstSignableDoc,
    JobDescriptionDtl,
    JobDescriptionHdr,
    MstCertInstitute,
    MstCompetency,
    MstEd,
    MstEdType,
    MstAreaOfInterest,
    MstMitc,
    MstContinent,
    MstCountry,
    MstCountryState,
    MstVesselDept,
    MstContactExposureType,
    MstContractor,
    MstCostCentre,
    MstCostCentreType,
    MstDepartment,
    MstEmailNotificationType,
    MstFsCategory,
    MstHazardType,
    MstHseActivity,
    MstHseConsumable,
    MstHseDrill,
    MstHseManhoursParty,
    MstHseMeeting,
    MstIndicatorSubtype,
    MstIndicatorType,
    MstInterviewer,
    FsCatgToRankMapping,
    FsEmpCurStatus,
    MstFsEmployee,
    FsCatgToRigTypeMapping,
    RankClassification,
    MstEmpNature,
    MstEmpType,
    NationalityToEmpTypeMapping,
    CrewChangeRelieverMapping,
    MstWorkgroup,
    WkgrpIndicatorTypeMapping,
    MstOrganisationalGrp,
    MstBusinessGrp,
    MstCompany,
    CostCentreToCompanyMapping,
    CompanyToLocationMapping,
    RigSiteMapping,
    RigCrewException,
    MstCrewGrp,
    CrewScheduleException,
    MstOperator,
    MstPartsOfBody,
    MstQhseCategory,
    MstRank,
    MstRig,
    MstRigType,
    MstRigSubtype,
    MstRigOperation,
    MstUser,
    MstUserFsCatgMapping,
    MstUserRigMapping,
    MstCurrency,
    MstDrillingOperation,
    MstDrillingRate,
    MstDrillingSection,
    MstDrillingWorkShift,
    MstLocation,
    ProjectContract,
    ProjectContractDtl,
    DieselPrice,
    ProjectDrillingRate,
    IlmRateTerm,
    RigMonthPlan,
    RigToEmailMapping,
    ReportingStructure,
    TravelEligibility,
    UserProfile,
    MstItAssetType,
    MstItAssetSubtype,
    MstItAssetMfg,
    MstItAssetModel,
    MstxVendor,
    MstItAsset,
    MstCompanyLocation,
    MstCompanyLocType,
    MstCompanyLocOwnership,
    ItAssetHolder,
    MstVendorType,
    MstItAccessory,
    ItAccessoryHolder,
    MstFinancialYear,
    MstBussCertIssueAuthority,
    MstBussCertType,
    MstBussCert,
    MstCertType,
    MstCert,
    MstQualification,
    MstServType,
    MstServSubtype,
    MstFsCatgToSstype,
    MstIncidentType,
    MstIncidentCause,
    MstIncidentSubcause,
    MstWorkLocation,
    MstRelationDtl,
    MstLeavingReason,
    MstLeavingReasonDtl,
    MstBusinessSystem,
    MailAlertDtl,
    MailAlertToUser,
    MailRecipientMapping,
    NotificationTrigger,
    MstApprovalCode,
    RigCert,
    RigCertSchedule,
    MstActivity,
)
from .masters_serializers import (
    AlertSenderSerializer,
    DocToSignMappingSerializer,
    MstSignableDocSerializer,
    JobDescriptionDtlSerializer,
    JobDescriptionHdrSerializer,
    MstCertInstituteSerializer,
    MstCertTypeSerializer,
    MstCertSerializer,
    MstQualificationSerializer,
    MstServTypeSerializer,
    MstServSubtypeSerializer,
    MstFsCatgToSstypeSerializer,
    MstIncidentTypeSerializer,
    MstIncidentCauseSerializer,
    MstIncidentSubcauseSerializer,
    MstWorkLocationSerializer,
    MstRelationDtlSerializer,
    MstLeavingReasonSerializer,
    MstLeavingReasonDtlSerializer,
    MstBusinessSystemSerializer,
    MailAlertDtlSerializer,
    MailAlertToUserSerializer,
    MailRecipientMappingSerializer,
    NotificationTriggerSerializer,
    MstApprovalCodeSerializer,
    MstCompetencySerializer,
    MstEdSerializer,
    MstEdTypeSerializer,
    MstAreaOfInterestSerializer,
    MstMitcSerializer,
    MstContinentSerializer,
    MstCountrySerializer,
    MstCountryStateSerializer,
    MstVesselDeptSerializer,
    MstContactExposureTypeSerializer,
    MstContractorSerializer,
    MstCostCentreSerializer,
    MstCostCentreTypeSerializer,
    MstDepartmentSerializer,
    MstEmailNotificationTypeSerializer,
    MstFsCategorySerializer,
    MstHazardTypeSerializer,
    MstHseActivitySerializer,
    MstHseConsumableSerializer,
    MstHseDrillSerializer,
    MstHseManhoursPartySerializer,
    MstHseMeetingSerializer,
    MstIndicatorSubtypeSerializer,
    MstIndicatorTypeSerializer,
    MstInterviewerSerializer,
    FsCatgToRankMappingSerializer,
    FsEmpCurStatusSerializer,
    MstFsEmployeeSerializer,
    FsCatgToRigTypeMappingSerializer,
    RankClassificationSerializer,
    MstEmpNatureSerializer,
    MstEmpTypeSerializer,
    NationalityToEmpTypeMappingSerializer,
    CrewChangeRelieverMappingSerializer,
    MstWorkgroupSerializer,
    WkgrpIndicatorTypeMappingSerializer,
    MstOrganisationalGrpSerializer,
    MstBusinessGrpSerializer,
    MstCompanySerializer,
    CostCentreToCompanyMappingSerializer,
    CompanyToLocationMappingSerializer,
    RigSiteMappingSerializer,
    RigCrewExceptionSerializer,
    MstCrewGrpSerializer,
    CrewScheduleExceptionSerializer,
    MstOperatorSerializer,
    MstPartsOfBodySerializer,
    MstQhseCategorySerializer,
    MstRankSerializer,
    MstRigSerializer,
    MstRigTypeSerializer,
    MstRigSubtypeSerializer,
    MstRigOperationSerializer,
    MstUserSerializer,
    MstUserFsCatgMappingSerializer,
    MstUserRigMappingSerializer,
    DieselPriceSerializer,
    MstCurrencySerializer,
    IlmRateTermSerializer,
    RigMonthPlanSerializer,
    RigToEmailMappingSerializer,
    MstDrillingOperationSerializer,
    MstDrillingRateSerializer,
    MstDrillingSectionSerializer,
    MstDrillingWorkShiftSerializer,
    MstLocationSerializer,
    ProjectContractDtlSerializer,
    ProjectContractSerializer,
    ProjectDrillingRateSerializer,
    ReportingStructureSerializer,
    TravelEligibilitySerializer,
    MstItAssetTypeSerializer,
    MstItAssetSubtypeSerializer,
    MstItAssetMfgSerializer,
    MstItAssetModelSerializer,
    MstxVendorSerializer,
    MstItAssetSerializer,
    MstCompanyLocationSerializer,
    MstCompanyLocTypeSerializer,
    MstCompanyLocOwnershipSerializer,
    ItAssetHolderSerializer,
    MstVendorTypeSerializer,
    MstItAccessorySerializer,
    ItAccessoryHolderSerializer,
    MstFinancialYearSerializer,
    MstBussCertIssueAuthoritySerializer,
    MstBussCertTypeSerializer,
    MstBussCertSerializer,
    RigCertSerializer,
    RigCertScheduleSerializer,
    MstActivitySerializer,
)
from .media_uploads import IMAGE_EXTENSIONS, RESUME_EXTENSIONS, media_url, next_sequence, resume_stem, save_media_file
from .lookup_consumers import LOOKUP_CONSUMERS
from .permissions import HasLookupAccess, HasMenuPermission, HasMenuPermissionOrLookup, get_user_access, holds_a_right_on



def _join_names(*parts):
    return " ".join(p for p in parts if p)


class BaseMasterViewSet(viewsets.ModelViewSet):
    """
    Shared CRUD behaviour for the simple lookup-table masters: gated by the
    real per-action User Rights permission (view/add/edit/delete on
    entity_key), stamps cr_/mod_ user+timestamp, audits create/update/delete,
    and turns a blocked delete (FK still points at this row) into a clean 400
    instead of a raw database error.

    Subclasses set: entity_key (audit/menu key), name_field (for audit
    labels and default ordering), reference_checks (list of
    (related_manager_accessor, human_label) — every other in-schema master
    that FKs to this one, so check-delete/destroy can report exactly what's
    blocking a deletion instead of a raw DB error), and optionally
    active_field (the model's real Active-flag column, if it has one) to
    turn on generic ?active=Y/N filtering.

    Generic list-page sort/filter, on by default for every subclass that
    doesn't override get_queryset itself: ?ordering=name / -name sorts by
    name_field (frontend only ever needs to know its own nameField, not
    the real column), and ?active=Y/N filters on active_field when set.
    """

    permission_classes = [HasMenuPermissionOrLookup]
    entity_key = None
    name_field = None
    reference_checks = []
    # Lookup reads: a person who holds View, Add or Edit on a page that picks from this list (the pages are generated
    # from the frontend into core/lookup_consumers.py) may list/retrieve it as a dropdown source, getting only its lookup
    # fields (see lookup_field_names), even without View on this master. Nobody else may: being signed in is not enough.
    # Set lookup = False for a master whose rows must stay private (job descriptions, ...); lookup_fields adds extra
    # plain columns a dropdown needs beyond the id, the name, the active flag, foreign-key ids and derived names.
    lookup = True
    lookup_fields = ()
    # A master with no single name column (a mapping, a rate table) can still serve a dropdown: set lookup_force = True
    # and list the plain columns the dropdown needs in lookup_fields (ids, derived names and foreign keys come free).
    lookup_force = False
    # Rows that are not a plain master, or that hold more than a dropdown needs (an incident, an IT asset, a mail alert):
    # lookup_strict = True returns exactly the columns in lookup_fields and nothing derived. Page data (a viewset whose
    # menu key does not start with "masters.") only serves lookups when it declares lookup_fields.
    lookup_strict = False
    # Extra menu keys allowed to pick from this list, for a need the frontend does not show (normally leave empty).
    lookup_consumers = ()
    # Set ONE of these when the master has an Active concept: active_field
    # for a real Y/N column, date_active_field for masters where "active"
    # is really "no end date yet, or one still in the future" (mapping_to /
    # eligible_to / exception_to / sign_to style columns).
    active_field = None
    date_active_field = None
    # Plain-value fields safe to filter on exactly via ?<field>=<value> —
    # e.g. Rank Classification's rank_class (J/S). Deliberately only for
    # small fixed-choice fields, not FK ids (those already have their own
    # remote-search pickers on the frontend).
    filterable_fields = []
    # Serializer fields to leave out of the CSV export only — e.g. a
    # SerializerMethodField that exists purely to feed a frontend widget
    # (Drilling Information's latitude_decimal/longitude_decimal, computed
    # for the Leaflet map) and isn't itself real column data worth exporting
    # alongside the actual latitude/longitude strings.
    export_exclude_fields = []
    # Write the CSV export as a stream (rows leave as they are read, in chunks)
    # instead of building the whole file in memory first. Same file, but it starts
    # downloading at once and uses little memory on a big table. Only for viewsets
    # whose serializer runs no queries of its own per row: the stream keeps one
    # database cursor open while it serializes, and SQL Server (without MARS)
    # refuses a second query on that connection.
    export_streaming = False
    EXPORT_CHUNK = 1000  # under SQL Server's 2,100-parameter limit
    # Export only: fetch just the columns the serializer writes. A plain
    # select_related() pulls every column of every joined table, which is most of
    # what travels from the database when it sits on another server. Turned off
    # automatically for a serializer whose output cannot be read from its field
    # list (method fields, a custom to_representation).
    export_slim = True
    # For a serializer the fast path cannot read by itself, a viewset can spell the
    # difference out: {field: (database paths, function of those values)} stands in
    # for a method field, and {field: function of the raw value} for a value the
    # serializer reshapes in to_representation.
    export_computed = {}
    export_value_fns = {}

    def _slim_for_export(self, qs):
        if not self.export_slim:
            return qs
        try:
            ser_cls = self.get_serializer_class()
            ser = ser_cls()
            model = qs.model
            if ser_cls.to_representation is not serializers.ModelSerializer.to_representation:
                return qs
            only, joins = set(), set()
            for name, f in ser.fields.items():
                if f.write_only:
                    continue
                if isinstance(f, serializers.SerializerMethodField) or f.source == "*":
                    return qs
                attrs = f.source.split(".")
                last = attrs[-1]
                if len(attrs) == 1 and last.startswith("get_") and last.endswith("_display"):
                    attrs = [last[4:-8]]
                m = model
                for i, part in enumerate(attrs):
                    fld = m._meta.get_field(part)  # raises for a property / unknown name -> bail out
                    if i < len(attrs) - 1:
                        if not fld.is_relation:
                            return qs
                        joins.add("__".join(attrs[: i + 1]))
                        m = fld.related_model
                only.add("__".join(attrs))
            if not only:
                return qs
            qs = qs.select_related(None)
            if joins:
                qs = qs.select_related(*sorted(joins))
            return qs.only(*only)
        except Exception:
            return qs

    def _fast_export_rows(self, qs):
        """(fieldnames, row iterator) read straight from the database as plain
        values, skipping the model objects and the serializer run for every row —
        the bulk of an export's time. Gives the same values the serializer would.
        None when the serializer cannot be read that way (the caller then falls
        back to the serializer)."""
        if not self.export_slim:
            return None
        try:
            ser_cls = self.get_serializer_class()
            ser = ser_cls()
            model = qs.model
            if (ser_cls.to_representation is not serializers.ModelSerializer.to_representation
                    and not (self.export_computed or self.export_value_fns)):
                return None
            exclude = set(self.export_exclude_fields)
            plan = []  # (name, serializer field, value is already the raw id, choice labels, database path)
            for name, f in ser.fields.items():
                if f.write_only or name in exclude:
                    continue
                if isinstance(f, serializers.SerializerMethodField) and name in self.export_computed:
                    paths_, fn_ = self.export_computed[name]
                    plan.append((name, None, False, ("computed", fn_, len(paths_)), tuple(paths_)))
                    continue
                if isinstance(f, serializers.SerializerMethodField) or f.source == "*":
                    return None
                if isinstance(f, (serializers.BaseSerializer, serializers.ManyRelatedField, serializers.ListField,
                                  serializers.DictField, serializers.JSONField)):
                    return None
                is_pk = isinstance(f, serializers.PrimaryKeyRelatedField)
                if isinstance(f, serializers.RelatedField) and not is_pk:
                    return None
                attrs = f.source.split(".")
                choices = None
                if len(attrs) == 1 and attrs[0].startswith("get_") and attrs[0].endswith("_display"):
                    attrs = [attrs[0][4:-8]]
                    choices = dict(model._meta.get_field(attrs[0]).flatchoices)
                m = model
                for i, part in enumerate(attrs):
                    fld = m._meta.get_field(part)  # raises for a property / unknown name
                    if i < len(attrs) - 1:
                        if not fld.is_relation:
                            return None
                        m = fld.related_model
                plan.append((name, f, is_pk, choices, "__".join(attrs)))
            if not plan:
                return None
            flat = []
            for p in plan:
                flat.extend(p[4] if isinstance(p[4], tuple) else (p[4],))
            values = qs.select_related(None).values_list(*flat)
            fns = self.export_value_fns

            def rows():
                for tup in values.iterator(chunk_size=2000):
                    row = {}
                    i = 0
                    for (n, f, is_pk, ch, path) in plan:
                        if isinstance(path, tuple):
                            k = ch[2]
                            row[n] = ch[1](*tup[i:i + k])
                            i += k
                            continue
                        v = tup[i]
                        i += 1
                        if n in fns:
                            row[n] = fns[n](v)
                        elif v is None:
                            row[n] = None
                        elif is_pk:
                            row[n] = v
                        elif ch is not None:
                            row[n] = ch.get(v, v)
                        else:
                            row[n] = f.to_representation(v)
                    yield row

            gen = rows()
            first = next(gen, None)  # a field that cannot be read this way fails here, before anything is sent
            return [p[0] for p in plan], (itertools.chain([first], gen) if first is not None else iter(()))
        except Exception:
            return None

    def _export_fast(self, request, fast, filename, stream=False):
        fieldnames, rows = fast
        first = next(rows, None)

        class _Echo:
            def write(self, value):
                return value

        if first is None:
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
            response.write("\ufeff")
            self._audit_export(request, 0)
            return response
        titles = {f: f.replace("_", " ").title() for f in fieldnames}
        if stream:
            writer = export_safety.DictWriter(_Echo(), fieldnames=fieldnames)

            def body():
                yield "\ufeff"
                yield writer.writerow(titles)
                count = 1
                yield writer.writerow(first)
                for row in rows:
                    count += 1
                    yield writer.writerow(row)
                self._audit_export(request, count)

            response = StreamingHttpResponse(body(), content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
            response["X-Accel-Buffering"] = "no"
            return response
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
        response.write("\ufeff")
        writer = export_safety.DictWriter(response, fieldnames=fieldnames)
        writer.writerow(titles)
        writer.writerow(first)
        count = 1
        for row in rows:
            count += 1
            writer.writerow(row)
        self._audit_export(request, count)
        return response

    def _export_streamed(self, request, qs, filename):
        class _Echo:
            def write(self, value):
                return value

        def chunks():
            buf = []
            for obj in qs.iterator(chunk_size=self.EXPORT_CHUNK):
                buf.append(obj)
                if len(buf) >= self.EXPORT_CHUNK:
                    yield buf
                    buf = []
            if buf:
                yield buf

        fast = self._fast_export_rows(qs)
        if fast is not None:
            return self._export_fast(request, fast, filename, stream=True)
        source = chunks()
        first = next(source, None)
        exclude = set(self.export_exclude_fields)
        if first is None:
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
            response.write("\ufeff")
            self._audit_export(request, 0)
            return response
        first_rows = self.get_serializer(first, many=True).data
        fieldnames = [f for f in first_rows[0].keys() if f not in exclude]
        writer = export_safety.DictWriter(_Echo(), fieldnames=fieldnames)

        def stream():
            yield "\ufeff"  # BOM, see export() for why
            yield writer.writerow({f: f.replace("_", " ").title() for f in fieldnames})
            count = 0
            rows = first_rows
            while rows is not None:
                for row in rows:
                    count += 1
                    yield writer.writerow({k: v for k, v in row.items() if k not in exclude})
                nxt = next(source, None)
                rows = self.get_serializer(nxt, many=True).data if nxt is not None else None
            self._audit_export(request, count)

        response = StreamingHttpResponse(stream(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
        response["X-Accel-Buffering"] = "no"  # let a reverse proxy pass the stream through
        return response

    def _apply_active_filter(self, qs):
        """Shared by the default get_queryset below and by subclasses that
        override get_queryset for their own ordering/scoping — call this
        from inside that override to still get ?active=Y/N support."""
        if self.active_field:
            active = self.request.query_params.get("active")
            # Some legacy rows have '' rather than a real 'N' — treat
            # anything but an explicit 'Y' as Inactive rather than
            # requiring an exact 'N' match (same reasoning as IT Asset's
            # Allocated flag elsewhere in this app).
            if active == "Y":
                qs = qs.filter(**{self.active_field: "Y"})
            elif active == "N":
                qs = qs.exclude(**{self.active_field: "Y"})
        elif self.date_active_field:
            active = self.request.query_params.get("active")
            if active in ("Y", "N"):
                from django.utils import timezone

                today = timezone.now().date()
                ongoing = Q(**{f"{self.date_active_field}__isnull": True}) | Q(
                    **{f"{self.date_active_field}__gte": today}
                )
                qs = qs.filter(ongoing) if active == "Y" else qs.exclude(ongoing)
        return qs

    def _apply_filterable_fields(self, qs):
        for field in self.filterable_fields:
            value = self.request.query_params.get(field)
            if value:
                qs = qs.filter(**{field: value})
        return qs

    def get_queryset(self):
        qs = self._apply_filterable_fields(self._apply_active_filter(self.queryset))
        ordering = self.request.query_params.get("ordering")
        if ordering in ("name", "-name"):
            qs = qs.order_by(f"-{self.name_field}" if ordering.startswith("-") else self.name_field)
        else:
            qs = qs.order_by(self.name_field)
        return qs

    @classmethod
    def is_lookup_capable(cls):
        """Can this list serve lookup reads at all? A master table can (unless it opts out); page data only if it
        declares the columns a dropdown may read."""
        if not cls.lookup:
            return False
        if str(cls.entity_key or "").startswith("masters."):
            name = cls.name_field
            return bool(cls.lookup_force or (name and not str(name).endswith("_id")) or cls.lookup_fields)
        return bool(cls.lookup_fields)

    def lookup_consumer_keys(self):
        return tuple(LOOKUP_CONSUMERS.get(self.entity_key, ())) + tuple(self.lookup_consumers)

    def lookup_allowed(self):
        """True for someone who holds View, Add or Edit on a page that picks from this list (and on no page, nothing)."""
        if not self.is_lookup_capable():
            return False
        return holds_a_right_on(self.request, self.lookup_consumer_keys())

    def _lookup_only(self):
        """True for a person who may read this master only as a dropdown source (no View right on it)."""
        cached = getattr(self, "_lookup_only_cache", None)
        if cached is None:
            user = getattr(self.request, "user", None)
            if not user or not user.is_authenticated:
                cached = False
            else:
                access = get_user_access(self.request)
                cached = not access["is_admin"] and not access["perms"].get(self.entity_key, {}).get("view")
            self._lookup_only_cache = cached
        return cached

    def lookup_field_names(self, serializer_fields):
        """The columns a lookup read may return: the id, the name, the active flag, foreign-key ids (they only point
        at other lookup rows), names derived from a related row, and anything the master lists in lookup_fields."""
        model = self.get_queryset().model
        allowed = {model._meta.pk.name, *self.lookup_fields}
        for attr in (self.name_field, self.active_field, self.date_active_field):
            if attr:
                allowed.add(attr)
        if self.lookup_strict or not str(self.entity_key or "").startswith("masters."):
            return allowed  # exactly the declared columns, nothing derived
        for name, f in serializer_fields.items():
            try:
                if model._meta.get_field(name).is_relation:
                    allowed.add(name)
                    continue
            except Exception:
                pass
            source = getattr(f, "source", "") or ""
            if getattr(f, "read_only", False) and ("." in source or name.endswith("_name")):
                allowed.add(name)
        return allowed

    def get_serializer(self, *args, **kwargs):
        """?fields=a,b,c trims the response to just those fields — opt-in,
        so nothing changes for callers that don't pass it. Exists because a
        FK/lookup picker (RemoteCombobox) or a filter dropdown often only
        needs an id and a label out of a master that otherwise carries
        15-20 columns and several derived FK-name fields; profiling a
        318-row Company fetch found ~40ms of real query time next to
        ~100ms of pure DRF serialization for columns nothing on the page
        reads. Applied by popping fields off the already-built serializer
        rather than swapping in a different serializer class, which is the
        standard DRF idiom for this and keeps validation/read-only rules
        untouched for whatever fields remain."""
        serializer = super().get_serializer(*args, **kwargs)
        # Read-only actions only — trimming fields on a create/update
        # serializer would silently drop them from validation too, not just
        # the response, which could corrupt a write if this param ever got
        # attached to one by mistake.
        fields_param = self.request.query_params.get("fields") if self.action in ("list", "retrieve") else None
        if fields_param:
            allowed = {f.strip() for f in fields_param.split(",") if f.strip()}
            target = getattr(serializer, "child", serializer)
            for name in set(target.fields) - allowed:
                target.fields.pop(name)
        # A person reading this master only as a dropdown source never gets more than its lookup fields, whatever
        # ?fields= asks for (or omits).
        if self.action in ("list", "retrieve") and self._lookup_only():
            target = getattr(serializer, "child", serializer)
            keep = self.lookup_field_names(target.fields)
            for name in set(target.fields) - keep:
                target.fields.pop(name)
        return serializer

    def label_for(self, instance):
        """Override when the model has no plain name_field (e.g. FK-combo
        rows like TravelEligibility) to build a readable audit label."""
        return getattr(instance, self.name_field, "")

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request):
        """CSV export, generic across every master — whatever the list
        endpoint currently returns (same search/ordering/active/filterable
        params already applied via get_queryset, plus DRF's own ?search=)
        is what gets exported, so "export" always matches what's on
        screen. Columns are exactly the serializer's own fields — every
        master gets this for free, at the cost of raw field names rather
        than hand-picked friendly ones."""
        qs = self._slim_for_export(self.filter_queryset(self.get_queryset()))
        filename = (self.entity_key or "export").split(".")[-1]
        if self.export_streaming:
            return self._export_streamed(request, qs, filename)
        fast = self._fast_export_rows(qs)
        if fast is not None:
            return self._export_fast(request, fast, filename)
        serializer = self.get_serializer(qs, many=True)
        rows = serializer.data
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
        # Excel ignores the response's own charset and guesses the file's
        # encoding from its bytes, defaulting to the OS codepage (Windows-
        # 1252) rather than UTF-8 — any non-ASCII character (e.g. Drilling
        # Information's ° in the coordinate columns) comes out as mojibake
        # ("22¬∞47'...") without this BOM telling Excel it's really UTF-8.
        # Every master's export shares this one method, so this fixes it
        # everywhere at once, not just for this one field.
        response.write("\ufeff")
        if not rows:
            self._audit_export(request, len(rows))
            return response
        exclude = set(self.export_exclude_fields)
        fieldnames = [f for f in rows[0].keys() if f not in exclude]
        writer = export_safety.DictWriter(response, fieldnames=fieldnames)
        writer.writerow({f: f.replace("_", " ").title() for f in fieldnames})
        for row in rows:
            writer.writerow({k: v for k, v in row.items() if k not in exclude})
        self._audit_export(request, len(rows))
        return response

    def _audit_export(self, request, row_count):
        """Same shape as the report exports' own _audit_export in
        reports_views.py — the filters that produced the download go in
        the changes column (no real "old" side for an export, so it's left
        blank) rather than inventing a separate audit shape for this one
        action."""
        changes = {
            k: {"old": None, "new": v} for k, v in request.query_params.items() if v not in (None, "")
        }
        changes["rows_exported"] = {"old": None, "new": row_count}
        title = (self.entity_key or "export").split(".")[-1].replace("_", " ").title()
        _audit.record_action(request, "export", self.entity_key, record_label=f"{title} export", changes=changes)

    def _current_user_id(self, request):
        try:
            return UserProfile.objects.get(user_login_id=request.user.username).user_id
        except UserProfile.DoesNotExist:
            return None

    # Fields that are bookkeeping, not user-entered data — never shown in a diff.
    _AUDIT_SKIP = {"cr_user_id", "cr_dt", "mod_user_id", "mod_dt"}

    def _snapshot(self, instance):
        """{field_name: value} for every real field on the instance, skipping the PK and the
        audit bookkeeping columns. FK fields use the raw id. See audit.snapshot."""
        return _audit.snapshot(instance)

    def _diff(self, old, new):
        return {
            k: {"old": old.get(k), "new": new.get(k)} for k in new if old.get(k) != new.get(k)
        }

    def perform_create(self, serializer):
        from django.utils import timezone

        uid = self._current_user_id(self.request)
        instance = serializer.save(cr_user_id=uid or 1, cr_dt=timezone.now())
        changes = {
            k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")
        }
        _audit.record_action(
            self.request, "create", self.entity_key, instance.pk, self.label_for(instance), changes or None,
            target=instance,
        )

    def perform_update(self, serializer):
        from django.utils import timezone

        old_snapshot = self._snapshot(serializer.instance)
        uid = self._current_user_id(self.request)
        instance = serializer.save(mod_user_id=uid, mod_dt=timezone.now())
        changes = self._diff(old_snapshot, self._snapshot(instance))
        _audit.record_action(
            self.request, "update", self.entity_key, instance.pk, self.label_for(instance), changes or None,
            target=instance,
        )

    def _references(self, instance):
        references = []
        for accessor, label in self.reference_checks:
            count = getattr(instance, accessor).count()
            if count:
                references.append({"label": label, "count": count})
        return references

    @action(detail=True, methods=["get"], url_path="check-delete")
    def check_delete(self, request, pk=None):
        instance = self.get_object()
        references = self._references(instance)
        return Response({"can_delete": not references, "references": references})

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        references = self._references(instance)
        if references:
            return Response(
                {
                    "error": "This record is still referenced elsewhere and can't be deleted.",
                    "references": references,
                },
                status=400,
            )

        label = self.label_for(instance)
        pre = _audit.before_delete(instance)  # the row and the rows that go with it, for the audit trail
        try:
            instance.delete()
        except ProtectedError:
            # Safety net for any reference this viewset doesn't know to check yet.
            return Response(
                {"error": "This record is still referenced elsewhere and can't be deleted."},
                status=400,
            )
        _audit.log_deleted(request, self.entity_key, label, pre)
        return Response(status=204)


class MstCostCentreTypeViewSet(BaseMasterViewSet):
    queryset = MstCostCentreType.objects.all()
    serializer_class = MstCostCentreTypeSerializer
    entity_key = "masters.cost_centre_types"
    name_field = "cost_centre_type_name"
    active_field = "cost_centre_type_active"
    reference_checks = [("cost_centres", "Cost Centres")]
    search_fields = ["cost_centre_type_name", "cost_centre_type_shortname"]


class MstContractorViewSet(BaseMasterViewSet):
    queryset = MstContractor.objects.all()
    serializer_class = MstContractorSerializer
    entity_key = "masters.contractors"
    name_field = "contractor_name"
    search_fields = ["contractor_name"]


class MstCertInstituteViewSet(BaseMasterViewSet):
    queryset = MstCertInstitute.objects.select_related("location").all()
    serializer_class = MstCertInstituteSerializer
    entity_key = "masters.cert_institutes"
    name_field = "cert_institute_name"
    filterable_fields = ["location"]
    search_fields = ["cert_institute_name", "cert_institute_shortname"]


class MstBussCertIssueAuthorityViewSet(BaseMasterViewSet):
    queryset = MstBussCertIssueAuthority.objects.all()
    serializer_class = MstBussCertIssueAuthoritySerializer
    entity_key = "masters.buss_cert_issue_authorities"
    name_field = "buss_cert_issue_authority"
    search_fields = ["buss_cert_issue_authority", "buss_cert_issue_abrv"]


class MstBussCertTypeViewSet(BaseMasterViewSet):
    queryset = MstBussCertType.objects.all()
    serializer_class = MstBussCertTypeSerializer
    entity_key = "masters.buss_cert_types"
    name_field = "buss_cert_type"
    search_fields = ["buss_cert_type", "buss_cert_type_abrv"]


class MstBussCertViewSet(BaseMasterViewSet):
    queryset = MstBussCert.objects.select_related("buss_cert_type").all()
    serializer_class = MstBussCertSerializer
    entity_key = "masters.buss_certs"
    name_field = "buss_cert_name"
    active_field = "buss_cert_active"
    search_fields = ["buss_cert_name", "buss_cert_type__buss_cert_type"]


class MstCertTypeViewSet(BaseMasterViewSet):
    queryset = MstCertType.objects.all()
    serializer_class = MstCertTypeSerializer
    entity_key = "masters.cert_types"
    name_field = "cert_type_name"
    reference_checks = [("certs", "Certificates")]
    search_fields = ["cert_type_name", "cert_type_abrv"]


class MstCertViewSet(BaseMasterViewSet):
    queryset = MstCert.objects.select_related("cert_type", "vessel_dept").all()
    serializer_class = MstCertSerializer
    entity_key = "masters.certs"
    name_field = "cert_name"
    search_fields = ["cert_name", "cert_type__cert_type_name"]


class MstQualificationViewSet(BaseMasterViewSet):
    queryset = MstQualification.objects.all()
    serializer_class = MstQualificationSerializer
    entity_key = "masters.qualifications"
    name_field = "qualification_name"
    search_fields = ["qualification_name", "qualification_abrv"]


class MstServTypeViewSet(BaseMasterViewSet):
    queryset = MstServType.objects.all()
    serializer_class = MstServTypeSerializer
    entity_key = "masters.serv_types"
    name_field = "serv_type_name"
    reference_checks = [("fs_catg_mappings", "FS Category To Service Subtype")]
    search_fields = ["serv_type_name", "serv_type_abrv"]


class MstServSubtypeViewSet(BaseMasterViewSet):
    queryset = MstServSubtype.objects.all()
    serializer_class = MstServSubtypeSerializer
    entity_key = "masters.serv_subtypes"
    name_field = "serv_subtype_name"
    reference_checks = [("fs_catg_mappings", "FS Category To Service Subtype")]
    search_fields = ["serv_subtype_name", "serv_subtype_abrv"]


class MstFsCatgToSstypeViewSet(BaseMasterViewSet):
    queryset = MstFsCatgToSstype.objects.select_related(
        "fs_category", "emp_type", "serv_type", "serv_subtype"
    ).all()
    serializer_class = MstFsCatgToSstypeSerializer
    entity_key = "masters.fs_catg_to_sstype"
    search_fields = ["fs_category__fs_category_name", "serv_subtype__serv_subtype_name"]

    def get_queryset(self):
        return self.queryset.order_by(
            "fs_category__fs_category_name", "emp_type__emp_type_name", "serv_subtype__serv_subtype_name"
        )

    def label_for(self, instance):
        return (
            f"{instance.fs_category.fs_category_name} — {instance.emp_type.emp_type_name} — "
            f"{instance.serv_type.serv_type_name} — {instance.serv_subtype.serv_subtype_name}"
        )


class MstIncidentTypeViewSet(BaseMasterViewSet):
    queryset = MstIncidentType.objects.all()
    serializer_class = MstIncidentTypeSerializer
    entity_key = "masters.incident_types"
    name_field = "incident_type"
    search_fields = ["incident_type", "incident_abrv"]


class MstIncidentCauseViewSet(BaseMasterViewSet):
    queryset = MstIncidentCause.objects.all()
    serializer_class = MstIncidentCauseSerializer
    entity_key = "masters.incident_causes"
    name_field = "incident_cause_desc"
    reference_checks = [("subcauses", "Incident Subcause")]
    search_fields = ["incident_cause_desc"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        # incident_cause_category: 'I' Immediate / 'R' Root / 'B' Both — the
        # same lookup backs both Incident.immediate_incident_cause (I/B) and
        # IncidentRootCause.root_cause (R/B), so each picker scopes itself
        # with ?scope=immediate or ?scope=root rather than showing every row.
        scope = self.request.query_params.get("scope")
        if scope == "immediate":
            qs = qs.filter(incident_cause_category__in=["I", "B"])
        elif scope == "root":
            qs = qs.filter(incident_cause_category__in=["R", "B"])
        return qs.order_by(self.name_field)


class MstIncidentSubcauseViewSet(BaseMasterViewSet):
    queryset = MstIncidentSubcause.objects.select_related("incident_cause").all()
    serializer_class = MstIncidentSubcauseSerializer
    entity_key = "masters.incident_subcauses"
    name_field = "incident_subcause"
    search_fields = ["incident_subcause", "incident_cause__incident_cause_desc"]


class MstWorkLocationViewSet(BaseMasterViewSet):
    queryset = MstWorkLocation.objects.all()
    serializer_class = MstWorkLocationSerializer
    entity_key = "masters.work_locations"
    name_field = "work_location"
    search_fields = ["work_location"]


class MstRelationDtlViewSet(BaseMasterViewSet):
    queryset = MstRelationDtl.objects.all()
    serializer_class = MstRelationDtlSerializer
    entity_key = "masters.relations"
    name_field = "relation"
    search_fields = ["relation"]


class MstLeavingReasonViewSet(BaseMasterViewSet):
    queryset = MstLeavingReason.objects.all()
    serializer_class = MstLeavingReasonSerializer
    entity_key = "masters.leaving_reasons"
    name_field = "leaving_reason"
    reference_checks = [("details", "Leaving Reason Details")]
    search_fields = ["leaving_reason"]


class MstLeavingReasonDtlViewSet(BaseMasterViewSet):
    queryset = MstLeavingReasonDtl.objects.select_related("leaving_reason").all()
    serializer_class = MstLeavingReasonDtlSerializer
    entity_key = "masters.leaving_reason_details"
    name_field = "leaving_reason_dtl"
    search_fields = ["leaving_reason_dtl", "leaving_reason__leaving_reason"]


class MstBusinessSystemViewSet(BaseMasterViewSet):
    queryset = MstBusinessSystem.objects.all()
    serializer_class = MstBusinessSystemSerializer
    entity_key = "masters.business_systems"
    name_field = "buss_system_dtl"
    search_fields = ["buss_system_dtl", "buss_system_abrv"]


class MailAlertDtlViewSet(BaseMasterViewSet):
    queryset = MailAlertDtl.objects.all()
    serializer_class = MailAlertDtlSerializer
    entity_key = "masters.mail_alerts"
    # Picked from in the recipient and trigger forms.
    lookup_strict = True
    lookup_fields = ('alert_id', 'alert_name')
    name_field = "alert_name"
    active_field = "alert_active"
    reference_checks = [("recipients", "Alert Recipients")]
    search_fields = ["alert_name", "mail_subject"]


class MailAlertToUserViewSet(BaseMasterViewSet):
    queryset = MailAlertToUser.objects.select_related("alert", "user").all()
    serializer_class = MailAlertToUserSerializer
    entity_key = "masters.mail_alert_to_users"
    # Picked from in the Mail Recipient Mapping form.
    lookup_strict = True
    lookup_fields = ('mail_alert_to_user_id', 'display_label', 'mail_alert_to_user_label')
    name_field = "email_addr"
    date_active_field = "mail_alert_to"  # receiving now = To is blank or not yet passed (notification_triggers also needs From to have started)
    search_fields = ["email_addr", "alert__alert_name"]
    # Powers the Alert Details page's "View recipients" deep link
    # (?alert=<alert_id>) — filters this list down to just that alert's rows.
    filterable_fields = ["alert"]

    @action(detail=False, methods=["get"], url_path="user-email")
    def user_email(self, request):
        """The email of this user (?user=<id>), so choosing a user on the Alert To Users form fills the Email field. Only for holders of this
        page, so it does not widen who can read users' emails."""
        user = request.query_params.get("user", "")
        email = ""
        if user.isdigit():
            email = MstUser.objects.filter(pk=int(user)).values_list("user_email", flat=True).first() or ""
        return Response({"email": email})


class MailRecipientMappingViewSet(BaseMasterViewSet):
    queryset = MailRecipientMapping.objects.select_related("approval_code", "mail_alert_to_user", "mail_alert_to_user__alert").all()
    serializer_class = MailRecipientMappingSerializer
    entity_key = "masters.mail_recipient_mappings"
    name_field = "mail_recipient_mapping_id"
    filterable_fields = ["approval_code", "event_type"]
    search_fields = ["approval_code__approval_code", "mail_alert_to_user__email_addr"]

    def label_for(self, instance):
        # No plain name_field — an FK-combo row (approval code + event +
        # recipient), same reasoning as BaseMasterViewSet.label_for's own
        # docstring. The bare PK int would otherwise reach audit.record_action
        # as record_label and crash there (str-only slicing).
        return (
            f"{instance.approval_code.approval_code} / {instance.get_event_type_display()} "
            f"→ {instance.mail_alert_to_user.email_addr}"
        )


class NotificationTriggerViewSet(BaseMasterViewSet):
    queryset = NotificationTrigger.objects.select_related("alert").all()
    serializer_class = NotificationTriggerSerializer
    entity_key = "masters.notification_triggers"
    name_field = "notification_trigger_id"
    active_field = "notification_trigger_active"
    filterable_fields = ["entity_key", "action"]
    search_fields = ["entity_key", "action", "alert__alert_name"]

    def label_for(self, instance):
        # No plain name_field — an (entity_key, action) pair, same reasoning
        # as MailRecipientMappingViewSet.label_for above.
        return f"{instance.entity_key}.{instance.action} → {instance.alert.alert_name}"


class AlertSenderViewSet(BaseMasterViewSet):
    queryset = AlertSenderDtl.objects.select_related("alert").all()
    serializer_class = AlertSenderSerializer
    entity_key = "masters.alert_senders"
    name_field = "from_address"
    active_field = "is_active"
    search_fields = ["from_address", "mail_host", "alert__alert_name"]

    def label_for(self, instance):
        return f"{instance.alert.alert_name} → {instance.from_address}"


class MstEmailNotificationTypeViewSet(BaseMasterViewSet):
    queryset = MstEmailNotificationType.objects.all()
    serializer_class = MstEmailNotificationTypeSerializer
    entity_key = "masters.email_notification_types"
    name_field = "en_type_name"
    active_field = "en_type_active"
    search_fields = ["en_type_name"]


class MstApprovalCodeViewSet(BaseMasterViewSet):
    queryset = MstApprovalCode.objects.all()
    serializer_class = MstApprovalCodeSerializer
    entity_key = "masters.approval_codes"
    # Picked from in the Mail Recipient Mapping and Approver Mapping forms.
    lookup_strict = True
    lookup_fields = ('approval_code_id', 'approval_code', 'approval_code_name')
    name_field = "approval_code"
    active_field = "approval_active"
    reference_checks = [
        ("mail_recipient_mappings", "Mail Recipient Mapping"),
        ("approver_mappings", "Approver Mapping"),
    ]
    search_fields = ["approval_code", "approval_desc"]


class MstOperatorViewSet(BaseMasterViewSet):
    queryset = MstOperator.objects.select_related("location", "country").all()
    serializer_class = MstOperatorSerializer
    entity_key = "masters.operators"
    name_field = "operator_name"
    active_field = "operator_active"
    search_fields = ["operator_name", "operator_short_name"]


class MstRigTypeViewSet(BaseMasterViewSet):
    queryset = MstRigType.objects.all()
    serializer_class = MstRigTypeSerializer
    entity_key = "masters.rig_types"
    name_field = "rig_type_name"
    reference_checks = [("rigs", "Rigs"), ("subtypes", "Rig Subtypes")]
    search_fields = ["rig_type_name"]


class MstRigSubtypeViewSet(BaseMasterViewSet):
    queryset = MstRigSubtype.objects.select_related("rig_type").all()
    serializer_class = MstRigSubtypeSerializer
    entity_key = "masters.rig_subtypes"
    name_field = "rig_subtype_name"
    reference_checks = [("rigs", "Rigs")]
    search_fields = ["rig_subtype_name"]


class MstRigViewSet(BaseMasterViewSet):
    queryset = MstRig.objects.select_related("rig_type", "rig_subtype").all()
    serializer_class = MstRigSerializer
    entity_key = "masters.rigs"
    name_field = "rig_name"
    active_field = "rig_active"
    reference_checks = [
        ("cost_centres", "Cost Centres"),
        ("mstuserrigmapping_set", "User Rig Mapping"),
        ("site_mappings", "Rig Site Mapping"),
        ("projectcontractdtl_set", "Project Contract Details"),
        ("drilling_hdrs", "Drilling Information"),
        ("projectdrillingrate_set", "Project Drilling Rates"),
        ("mstdrillingworkshift_set", "Drilling Work Shift"),
        ("drilling_dtls", "Drilling Report"),
        ("incidents", "Incidents"),
        ("hazard_cards", "Hazard Cards"),
        ("approver_mapping_dtls", "Approver Mapping Details"),
    ]
    search_fields = ["rig_name", "rig_short_name"]


class MstCostCentreViewSet(BaseMasterViewSet):
    queryset = MstCostCentre.objects.select_related("cost_centre_type", "rig", "fs_emp", "location").all()
    serializer_class = MstCostCentreSerializer
    entity_key = "masters.cost_centres"
    name_field = "cost_centre_name"
    active_field = "cost_centre_active"
    search_fields = ["cost_centre_name", "old_cost_centre_name"]


class MstCompetencyViewSet(BaseMasterViewSet):
    queryset = MstCompetency.objects.select_related("department").all()
    serializer_class = MstCompetencySerializer
    entity_key = "masters.competency"
    name_field = "competency_name"
    active_field = "active"
    search_fields = ["competency_name"]


class MstEdTypeViewSet(BaseMasterViewSet):
    """Earning / Deduction (legacy Mst_ED_Type, 2 rows)."""

    queryset = MstEdType.objects.all()
    serializer_class = MstEdTypeSerializer
    entity_key = "masters.ed_types"
    name_field = "ed_type_name"
    search_fields = ["ed_type_name", "ed_type_abrv"]
    reference_checks = [("eds", "Earnings and Deductions")]


class MstAreaOfInterestViewSet(BaseMasterViewSet):
    """The areas of interest offered on the Applicant and FS Employee forms. Those records keep the name, so renaming a row here does not change a record that
    already holds the old name."""

    queryset = MstAreaOfInterest.objects.all()
    serializer_class = MstAreaOfInterestSerializer
    entity_key = "masters.areas_of_interest"
    name_field = "area_of_interest_name"
    active_field = "area_of_interest_active"
    search_fields = ["area_of_interest_name"]
    lookup_fields = ("area_of_interest_id", "area_of_interest_name")

    def get_queryset(self):
        return self._apply_active_filter(self.queryset).order_by("area_of_interest_name")


class MstMitcViewSet(BaseMasterViewSet):
    """The wording of the Most Important Terms and Conditions (new). The active version is copied into every new offer-letter signing link."""

    queryset = MstMitc.objects.all()
    serializer_class = MstMitcSerializer
    entity_key = "masters.mitc"
    name_field = "mitc_version"
    active_field = "mitc_active"
    search_fields = ["mitc_version"]
    lookup = False

    def destroy(self, request, *args, **kwargs):
        if self.get_object().mitc_active == "Y":
            return Response({"error": "This is the active version. Make another version active first, then delete this one."}, status=400)
        return super().destroy(request, *args, **kwargs)


class MstEdViewSet(BaseMasterViewSet):
    """Earnings and Deductions: the pay components (legacy Mst_ED). The Offer Letter page builds a letter from the ones flagged in_offer_letter."""

    queryset = MstEd.objects.select_related("ed_type").all()
    serializer_class = MstEdSerializer
    entity_key = "masters.eds"
    name_field = "ed_name"
    active_field = "ed_active"
    search_fields = ["ed_name", "ed_abrv"]
    filterable_fields = ["ed_type", "in_offer_letter"]
    reference_checks = [("letter_rows", "Offer letters")]


class MstDepartmentViewSet(BaseMasterViewSet):
    """Promoted from a read-only dropdown source to a real delegable master
    (General section) — reads stay open to any authenticated user via
    the lookup rule (any page that picks from it, see core/lookup_consumers.py) so the many forms that use Department as a
    lookup (Competency, User, IT Asset Holder, ...) keep working for
    everyone; only add/edit/delete now go through the real permission grid.
    List shows every row (active and inactive) like any other real master —
    dropdown consumers that only want active options filter with ?ids= or
    client-side, same as before."""

    queryset = MstDepartment.objects.all()
    serializer_class = MstDepartmentSerializer
    entity_key = "masters.departments"
    name_field = "dept_name"
    active_field = "dept_active"
    reference_checks = [
        ("competencies", "Competency"),
        ("users", "Users"),
        ("it_assets", "IT Assets"),
        ("it_asset_holdings", "IT Asset Holders"),
    ]
    # dept_name is the full name shown on the IT Asset Holder form's
    # Department picker (dept_dispname is a shorter display variant used
    # elsewhere) — search has to cover whichever field a caller displays,
    # so both (plus the abbreviation) are searchable regardless of which
    # one a given dropdown shows.
    search_fields = ["dept_name", "dept_dispname", "dept_abrv"]
    # Paginated like every other lookup (see MstUserViewSet) so the frontend
    # combobox can tell from `count` whether it's safe to preload in full.

    def get_queryset(self):
        # super() applies active_field/search/ordering the normal way — this
        # only adds the ?ids= narrowing on top, same as before.
        qs = super().get_queryset()
        ids = self.request.query_params.get("ids")
        if ids:
            qs = qs.filter(dept_id__in=[i for i in ids.split(",") if i.isdigit()])
        return qs


class MstFsCategoryViewSet(BaseMasterViewSet):
    queryset = MstFsCategory.objects.all()
    serializer_class = MstFsCategorySerializer
    entity_key = "masters.fs_categories"
    name_field = "fs_category_name"
    reference_checks = [
        ("ranks", "Ranks"),
        ("jobdescriptionhdr_set", "Job Descriptions"),
        ("traveleligibility_set", "Travel Eligibility"),
        ("reportingstructure_set", "Reporting Structure"),
        ("mstuserfscatgmapping_set", "User FS Category Mapping"),
        ("rig_type_mappings", "FS Category To Rig Type Mapping"),
        ("serv_subtype_mappings", "FS Category To Service Subtype Mapping"),
        ("nat_emp_type_mappings", "Nationality To Employee Type Mapping"),
        ("reliever_mappings", "Crew Change Reliever Mapping"),
        ("crew_exceptions", "Rig Crew Exception"),
        ("schedule_exceptions", "Crew Schedule Exception"),
    ]
    search_fields = ["fs_category_name"]


class MstRankViewSet(BaseMasterViewSet):
    queryset = MstRank.objects.select_related("fs_category", "vessel_dept").all()
    serializer_class = MstRankSerializer
    entity_key = "masters.ranks"
    name_field = "rank_name"
    # ReportingStructure.rank/reporting_rank are declared related_name="+"
    # (no reverse accessor at all), so they can't be checked here — a
    # delete blocked only by ReportingStructure still falls back to the
    # generic ProtectedError message rather than naming it specifically.
    reference_checks = [
        ("jd_headers", "Job Descriptions"),
        ("traveleligibility_set", "Travel Eligibility"),
        ("reliever_mappings_as_rank", "Crew Change Reliever Mapping (Rank)"),
        ("reliever_mappings_as_reliever", "Crew Change Reliever Mapping (Reliever Rank)"),
        ("crew_exceptions", "Rig Crew Exception"),
        ("schedule_exceptions", "Crew Schedule Exception"),
        ("incidents", "Incidents"),
        ("incidents_as_reporter", "Incidents (Reported By Rank)"),
        ("hazard_cards", "Hazard Cards"),
    ]
    search_fields = ["rank_name", "rank_abrv"]

    def get_queryset(self):
        qs = self.queryset
        fs_category_id = self.request.query_params.get("fs_category")
        if fs_category_id:
            qs = qs.filter(fs_category_id=fs_category_id)
        # ?business_system_id_6=Y: only the ranks used by Oilfield Services (what every Rank dropdown asks for)
        if self.request.query_params.get("business_system_id_6") == "Y":
            qs = qs.filter(business_system_id_6="Y")
        return qs.order_by(self.name_field)


class JobDescriptionHdrViewSet(BaseMasterViewSet):
    """Sections for a Rank's job description. GET supports ?rank=<id> to
    scope the list — the editor always works one rank at a time."""

    queryset = JobDescriptionHdr.objects.select_related("fs_category", "rank").prefetch_related(
        "details"
    )
    serializer_class = JobDescriptionHdrSerializer
    entity_key = "masters.job_descriptions"
    lookup = False  # private rows: never offered as a dropdown source to people without View rights on this master
    name_field = "jd_hdr_description"

    def get_queryset(self):
        qs = self.queryset
        rank_id = self.request.query_params.get("rank")
        if rank_id:
            qs = qs.filter(rank_id=rank_id)
        return qs

    def perform_create(self, serializer):
        from django.utils import timezone

        uid = self._current_user_id(self.request)
        rank = serializer.validated_data.get("rank")
        instance = serializer.save(
            cr_user_id=uid or 1,
            cr_dt=timezone.now(),
            fs_category_id=rank.fs_category_id,
        )
        changes = {
            k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")
        }
        _audit.record_action(
            self.request, "create", self.entity_key, instance.pk, instance.jd_hdr_description, changes or None,
            target=instance,
        )


class JobDescriptionDtlViewSet(BaseMasterViewSet):
    """Detail lines under one section. GET supports ?header=<id>."""

    queryset = JobDescriptionDtl.objects.select_related("header")
    serializer_class = JobDescriptionDtlSerializer
    entity_key = "masters.job_descriptions"
    lookup = False  # private rows: never offered as a dropdown source to people without View rights on this master
    name_field = "jd_dtl_description"

    def get_queryset(self):
        qs = self.queryset
        header_id = self.request.query_params.get("header")
        if header_id:
            qs = qs.filter(header_id=header_id)
        return qs


class TravelEligibilityViewSet(BaseMasterViewSet):
    queryset = TravelEligibility.objects.select_related("rank", "fs_category").all()
    serializer_class = TravelEligibilitySerializer
    entity_key = "masters.travel_eligibility"
    date_active_field = "eligible_to"
    lookup_force = True  # the Offer Letter page picks one; the label is "Rank — travel mode"
    lookup_fields = ("display_name",)
    search_fields = ["rank__rank_name", "travel_class"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        if ordering == "-name":
            return qs.order_by("-rank__rank_name", "travel_mode")
        return qs.order_by("rank__rank_name", "travel_mode")

    def label_for(self, instance):
        return f"{instance.rank.rank_name} — {instance.get_travel_mode_display()}"

    def perform_create(self, serializer):
        from django.utils import timezone

        uid = self._current_user_id(self.request)
        rank = serializer.validated_data.get("rank")
        instance = serializer.save(
            cr_user_id=uid or 1, cr_dt=timezone.now(), fs_category_id=rank.fs_category_id
        )
        changes = {
            k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")
        }
        _audit.record_action(
            self.request, "create", self.entity_key, instance.pk, self.label_for(instance), changes or None,
            target=instance,
        )

    def perform_update(self, serializer):
        from django.utils import timezone

        old_snapshot = self._snapshot(serializer.instance)
        uid = self._current_user_id(self.request)
        rank = serializer.validated_data.get("rank", serializer.instance.rank)
        instance = serializer.save(
            mod_user_id=uid, mod_dt=timezone.now(), fs_category_id=rank.fs_category_id
        )
        changes = self._diff(old_snapshot, self._snapshot(instance))
        _audit.record_action(
            self.request, "update", self.entity_key, instance.pk, self.label_for(instance), changes or None,
            target=instance,
        )


class ReportingStructureViewSet(BaseMasterViewSet):
    queryset = ReportingStructure.objects.select_related("rank", "reporting_rank").all()
    serializer_class = ReportingStructureSerializer
    entity_key = "masters.reporting_structure"
    search_fields = ["rank__rank_name", "reporting_rank__rank_name"]

    def get_queryset(self):
        return self.queryset.order_by("rank__rank_name")

    def label_for(self, instance):
        if instance.reporting_rank_id:
            return f"{instance.rank.rank_name} → {instance.reporting_rank.rank_name}"
        return f"{instance.rank.rank_name} (top of chain)"


class MstRigOperationViewSet(BaseMasterViewSet):
    queryset = MstRigOperation.objects.all()
    serializer_class = MstRigOperationSerializer
    entity_key = "masters.rig_operations"
    name_field = "rig_operation_name"
    search_fields = ["rig_operation_name"]


class MstContactExposureTypeViewSet(BaseMasterViewSet):
    queryset = MstContactExposureType.objects.all()
    serializer_class = MstContactExposureTypeSerializer
    entity_key = "masters.contact_exposure_types"
    name_field = "contact_expo_type_name"
    search_fields = ["contact_expo_type_name"]


class MstIndicatorTypeViewSet(BaseMasterViewSet):
    queryset = MstIndicatorType.objects.all()
    serializer_class = MstIndicatorTypeSerializer
    entity_key = "masters.indicator_types"
    name_field = "indicator_type_name"
    search_fields = ["indicator_type_name"]
    reference_checks = [("subtypes", "Indicator Subtypes")]

    def perform_create(self, serializer):
        from django.db.models import Max
        from django.utils import timezone

        uid = self._current_user_id(self.request)
        report_type = serializer.validated_data.get("report_type")
        next_order = (
            MstIndicatorType.objects.filter(report_type=report_type).aggregate(m=Max("indicator_type_order"))["m"]
            or 0
        ) + 1
        instance = serializer.save(
            cr_user_id=uid or 1, cr_dt=timezone.now(), indicator_type_order=next_order
        )
        changes = {
            k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")
        }
        _audit.record_action(
            self.request, "create", self.entity_key, instance.pk, self.label_for(instance), changes or None,
            target=instance,
        )


class MstIndicatorSubtypeViewSet(BaseMasterViewSet):
    queryset = MstIndicatorSubtype.objects.select_related("indicator_type").all()
    serializer_class = MstIndicatorSubtypeSerializer
    entity_key = "masters.indicator_subtypes"
    name_field = "indicator_subtype_name"
    search_fields = ["indicator_subtype_name", "indicator_type__indicator_type_name"]

    def perform_create(self, serializer):
        from django.db.models import Max
        from django.utils import timezone

        uid = self._current_user_id(self.request)
        indicator_type = serializer.validated_data.get("indicator_type")
        next_order = (
            MstIndicatorSubtype.objects.filter(indicator_type=indicator_type).aggregate(
                m=Max("indicator_subtype_order")
            )["m"]
            or 0
        ) + 1
        instance = serializer.save(
            cr_user_id=uid or 1, cr_dt=timezone.now(), indicator_subtype_order=next_order
        )
        changes = {
            k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")
        }
        _audit.record_action(
            self.request, "create", self.entity_key, instance.pk, self.label_for(instance), changes or None,
            target=instance,
        )


class MstPartsOfBodyViewSet(BaseMasterViewSet):
    queryset = MstPartsOfBody.objects.all()
    serializer_class = MstPartsOfBodySerializer
    entity_key = "masters.parts_of_body"
    name_field = "part_of_body_name"
    search_fields = ["part_of_body_name"]


class MstQhseCategoryViewSet(BaseMasterViewSet):
    queryset = MstQhseCategory.objects.all()
    serializer_class = MstQhseCategorySerializer
    entity_key = "masters.qhse_categories"
    name_field = "qhse_category_name"
    search_fields = ["qhse_category_name"]


class MstHseActivityViewSet(BaseMasterViewSet):
    queryset = MstHseActivity.objects.all()
    serializer_class = MstHseActivitySerializer
    entity_key = "masters.hse_activities"
    name_field = "hse_activity_name"
    search_fields = ["hse_activity_name"]


class MstHseConsumableViewSet(BaseMasterViewSet):
    queryset = MstHseConsumable.objects.all()
    serializer_class = MstHseConsumableSerializer
    entity_key = "masters.hse_consumables"
    name_field = "hse_consumable_name"
    search_fields = ["hse_consumable_name"]


class MstHseManhoursPartyViewSet(BaseMasterViewSet):
    queryset = MstHseManhoursParty.objects.select_related("cost_centre_type").all()
    serializer_class = MstHseManhoursPartySerializer
    entity_key = "masters.hse_manhours_parties"
    name_field = "hse_manhours_party_name"
    search_fields = ["hse_manhours_party_name"]
    filterable_fields = ["hse_manhours_party_type", "cost_centre_type"]


class MstHseMeetingViewSet(BaseMasterViewSet):
    queryset = MstHseMeeting.objects.all()
    serializer_class = MstHseMeetingSerializer
    entity_key = "masters.hse_meetings"
    name_field = "hse_meeting_type"
    search_fields = ["hse_meeting_type"]


class MstHseDrillViewSet(BaseMasterViewSet):
    queryset = MstHseDrill.objects.select_related("rig_type").all()
    serializer_class = MstHseDrillSerializer
    entity_key = "masters.hse_drills"
    name_field = "hse_drill_name"
    active_field = "hse_drill_active"
    # Legacy's Delete button is commented out on this page — a drill can
    # only be deactivated, never removed.
    http_method_names = ["get", "post", "put", "patch", "head", "options"]
    search_fields = ["hse_drill_name"]
    filterable_fields = ["rig_type"]


class MstHazardTypeViewSet(BaseMasterViewSet):
    queryset = MstHazardType.objects.all()
    serializer_class = MstHazardTypeSerializer
    entity_key = "masters.hazard_types"
    name_field = "haz_type_name"
    active_field = "haz_type_active"
    search_fields = ["haz_type_name"]


class LookupOnlyReadMixin:
    """For the small read-only lists that have no page of their own (users, employees, currencies, ...). They are
    readable only by an app admin or by someone who holds View, Add or Edit on a page that picks from them (generated
    into core/lookup_consumers.py from the frontend), and only the columns in lookup_fields come back (every column
    when it is empty)."""

    permission_classes = [HasLookupAccess]
    lookup = True
    lookup_entity = None
    lookup_fields = ()
    lookup_consumers = ()

    @classmethod
    def is_lookup_capable(cls):
        return bool(cls.lookup and cls.lookup_entity)

    def lookup_allowed(self):
        keys = tuple(LOOKUP_CONSUMERS.get(self.lookup_entity, ())) + tuple(self.lookup_consumers)
        return holds_a_right_on(self.request, keys)

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        if self.lookup_fields:
            target = getattr(serializer, "child", serializer)
            for name in set(target.fields) - set(self.lookup_fields):
                target.fields.pop(name)
        return serializer


class MstUserViewSet(LookupOnlyReadMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only lookup for other masters' User dropdowns. Not its own
    delegable master (User Management owns the real CRUD for Mst_User).

    Paginated (the default MastersPagination, not disabled) on purpose:
    the frontend combobox probes this endpoint's `count` to decide whether
    to preload the full list or fall back to server-side search, so a
    growing user roster degrades gracefully instead of silently truncating
    a preloaded dropdown at some hardcoded page size."""

    queryset = MstUser.objects.filter(user_active="Y").order_by("user_name")
    serializer_class = MstUserSerializer
    lookup_entity = "lookup.users"
    lookup_fields = ('user_id', 'user_name', 'display_name', 'emp_id', 'user_login_id')
    search_fields = ["user_name", "user_login_id"]

    def get_queryset(self):
        qs = self.queryset
        # IT Asset Holder's Employee picker only wants users that resolve
        # to a real emp_id (that's what actually gets saved) — a login
        # with no linked employee record isn't a valid pick there.
        if self.request.query_params.get("has_emp"):
            qs = qs.filter(emp_id__isnull=False)
        # Alert To Users and Doc To Sign list every user, active or not (?include_inactive=1).
        if self.request.query_params.get("include_inactive"):
            qs = MstUser.objects.order_by("user_name")
            if self.request.query_params.get("has_emp"):
                qs = qs.filter(emp_id__isnull=False)
        return qs


class MstUserRigMappingViewSet(BaseMasterViewSet):
    queryset = MstUserRigMapping.objects.select_related("user", "rig").all()
    serializer_class = MstUserRigMappingSerializer
    entity_key = "masters.user_rig_mapping"
    date_active_field = "mapping_to"
    search_fields = ["user__user_name", "user__user_login_id", "rig__rig_name"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by("-user__user_name" if ordering == "-name" else "user__user_name")

    def label_for(self, instance):
        return f"{instance.user.user_name} — {instance.rig.rig_name}"


class MstUserFsCatgMappingViewSet(BaseMasterViewSet):
    queryset = MstUserFsCatgMapping.objects.select_related("user", "fs_category").all()
    serializer_class = MstUserFsCatgMappingSerializer
    entity_key = "masters.user_category_mapping"
    date_active_field = "mapping_to"
    search_fields = ["user__user_name", "user__user_login_id", "fs_category__fs_category_name"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by("-user__user_name" if ordering == "-name" else "user__user_name")

    def label_for(self, instance):
        return f"{instance.user.user_name} — {instance.fs_category.fs_category_name}"


class MstSignableDocViewSet(BaseMasterViewSet):
    """The document names Document To Sign Mapping can use. A name still used by a mapping can't be deleted (switch it off instead)."""

    queryset = MstSignableDoc.objects.all()
    serializer_class = MstSignableDocSerializer
    entity_key = "masters.signable_docs"
    name_field = "signable_doc_name"
    active_field = "signable_doc_active"
    search_fields = ["signable_doc_name"]

    def _references(self, instance):
        count = DocToSignMapping.objects.filter(doc_name=instance.signable_doc_name).count()
        return [{"label": "Document To Sign Mappings", "count": count}] if count else []


class DocToSignMappingViewSet(BaseMasterViewSet):
    queryset = DocToSignMapping.objects.select_related("user").all()
    serializer_class = DocToSignMappingSerializer
    entity_key = "masters.doc_to_sign_mapping"
    date_active_field = "sign_to"
    search_fields = ["doc_name", "user__user_name", "user__user_login_id"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by("-doc_name" if ordering == "-name" else "doc_name")

    def label_for(self, instance):
        return f"{instance.doc_name} — {instance.user.user_name.strip() if instance.user_id else ''}"

    @action(detail=False, methods=["post"], url_path="upload-sign")
    def upload_sign(self, request):
        """Save a signature image under MEDIA_ROOT/signatures, named <user id>_<n> (n = the next free number, so a user's earlier signature,
        which older mappings may still point at, is never overwritten). Legacy files were named by employee id; the legacy media
        migration renames those the same way."""
        user_id = str(request.data.get("user_id") or "")
        f = request.FILES.get("file")
        if not user_id.isdigit() or not f:
            return Response({"error": "user_id and file are required"}, status=400)
        rel_path, error = save_media_file(f, "signatures", f"{user_id}_{next_sequence('signatures', user_id)}", allowed_extensions=IMAGE_EXTENSIONS, max_size_mb=2)
        if error:
            return Response({"error": error}, status=400)
        return Response({"path": rel_path, "url": media_url(request, rel_path)})


class MstInterviewerViewSet(BaseMasterViewSet):
    queryset = MstInterviewer.objects.select_related("user", "department").all()
    serializer_class = MstInterviewerSerializer
    entity_key = "masters.interviewer_mapping"
    active_field = "active"
    search_fields = ["user__user_name", "user__user_login_id", "department__dept_dispname"]

    def get_queryset(self):
        # Own ordering (no plain name_field on this FK-combo row) — but
        # still needs active_field applied, same as super().get_queryset()
        # would do for a master that could use its own ordering logic.
        return self._apply_active_filter(self.queryset).order_by("department__dept_dispname")

    def label_for(self, instance):
        return f"{instance.department.dept_dispname} — {instance.user.user_name}"

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    @action(detail=False, methods=["post"], url_path="upload-sign")
    def upload_sign(self, request):
        """Save an interviewer's signature under MEDIA_ROOT, named by the
        user's id — mirrors the legacy convention of an id-based filename
        (its data has e.g. /Images/Crew_Interviewer/470.zip) rather than the
        random-uuid naming an interim rewrite used before this app existed."""
        user_id = request.data.get("user_id")
        f = request.FILES.get("file")
        if not user_id or not f:
            return Response({"error": "user_id and file are required"}, status=400)

        rel_path, error = save_media_file(f, "interviewer_signatures", str(user_id), max_size_mb=5)
        if error:
            return Response({"error": error}, status=400)
        return Response({"path": rel_path, "url": media_url(request, rel_path)})


class FsCatgToRigTypeMappingViewSet(BaseMasterViewSet):
    """Which Rig Types a Fs Category applies to. GET supports
    ?fs_category=<id> to scope to one category's checklist — the custom
    frontend page manages one category's full Rig Type set at a time,
    toggling mapping_active rather than deleting rows."""

    queryset = FsCatgToRigTypeMapping.objects.select_related("fs_category", "rig_type").all()
    serializer_class = FsCatgToRigTypeMappingSerializer
    entity_key = "masters.fs_catg_to_rig_type_mapping"
    search_fields = ["fs_category__fs_category_name", "rig_type__rig_type_name"]

    def get_queryset(self):
        qs = self.queryset
        fs_category_id = self.request.query_params.get("fs_category")
        if fs_category_id:
            qs = qs.filter(fs_category_id=fs_category_id)
        return qs.order_by("fs_category__fs_category_name", "rig_type__rig_type_name")

    def label_for(self, instance):
        return f"{instance.fs_category.fs_category_name} — {instance.rig_type.rig_type_name}"


class FsCatgToRankMappingViewSet(BaseMasterViewSet):
    """Which Ranks belong to which FS Category. This is what the Training
    Group and Training Certificate to Rank Mapping pages offer ranks from, so
    a rank has to be mapped here before it can be picked there."""

    queryset = FsCatgToRankMapping.objects.select_related("fs_category", "rank", "vessel_dept").all()
    serializer_class = FsCatgToRankMappingSerializer
    entity_key = "masters.fs_catg_to_rank_mapping"
    search_fields = ["rank__rank_name", "fs_category__fs_category_name"]
    filterable_fields = ["fs_category", "rank"]

    def get_queryset(self):
        qs = self._apply_filterable_fields(self.queryset)
        if self.request.query_params.get("ordering") == "-name":
            return qs.order_by("-rank__rank_name", "-pk")
        return qs.order_by("rank__rank_name", "fs_category__fs_category_name", "pk")

    def label_for(self, instance):
        return f"{instance.fs_category.fs_category_name} — {instance.rank.rank_name}"

    def _references(self, instance):
        """Nothing points at a mapping row itself, but Training Groups and
        Certificate mappings still use the category + rank pair it allows. A
        repeated row (the old data has many) is free to delete; the last one
        for a pair is held back while either still uses it."""
        from .models import CertToRankMapping, HseTrainingGroupDtl

        if FsCatgToRankMapping.objects.filter(fs_category=instance.fs_category, rank=instance.rank).exclude(pk=instance.pk).exists():
            return []
        pair = {"fs_category": instance.fs_category, "rank": instance.rank}
        refs = []
        for model, label in ((HseTrainingGroupDtl, "Training Group ranks"), (CertToRankMapping, "Training Certificate rank mappings")):
            count = model.objects.filter(**pair).count()
            if count:
                refs.append({"label": label, "count": count})
        return refs


class MstFsEmployeeViewSet(BaseMasterViewSet):
    """FS employee master. The whole legacy row is here, identity numbers
    included, so access is whatever User Rights grants on this page."""

    queryset = MstFsEmployee.objects.select_related(
        "fs_category", "rank", "emp_type", "rig", "nationality", "home_town", "domicile_state",
        "qualification", "pp_country", "pp_place", "cdc_country", "cdc_place",
    ).all()
    serializer_class = MstFsEmployeeSerializer
    entity_key = "masters.fs_employees"
    # Picked from in the Employee Current Status form.
    lookup_strict = True
    lookup_fields = ('fs_emp_id', 'full_name', 'fs_emp_name', 'rank', 'rank_name')
    active_field = "fs_emp_active"
    filterable_fields = ["fs_category", "rank", "rig", "emp_type"]
    search_fields = ["fs_emp_fname", "fs_emp_mname", "fs_emp_lname", "fs_emp_staff_id", "rank__rank_name", "rig__rig_name"]
    export_computed = {"full_name": (("fs_emp_fname", "fs_emp_mname", "fs_emp_lname"), _join_names)}
    export_value_fns = {n: (lambda v: "Y" if v == "Y" else "N") for n in (
        "fs_emp_temporary", "fs_emp_active", "pp_ecnr", "key_personnel",
        "vfd_rig_exp", "scr_rig_exp", "hpht_exp", "erd_exp", "nov_exp", "canrig_exp")}

    def get_queryset(self):
        qs = self._apply_filterable_fields(self._apply_active_filter(self.queryset))
        resume = self.request.query_params.get("resume")
        if resume == "missing":
            qs = qs.exclude(dms_path_resume__startswith="fs_emp_resume/")
        elif resume == "present":
            qs = qs.filter(dms_path_resume__startswith="fs_emp_resume/")
        if self.request.query_params.get("ordering") == "-name":
            return qs.order_by("-fs_emp_lname", "-fs_emp_fname", "-pk")
        return qs.order_by("fs_emp_lname", "fs_emp_fname", "pk")

    def label_for(self, instance):
        return str(instance)

    def perform_update(self, serializer):
        """Changing the joining date also moves everything dated from the old one (legacy trigger Trg_MFSEMP_UPD_DOJ), in the same transaction."""
        from django.db import transaction

        from hr.employee_dates import on_doj_changed

        old_doj = serializer.instance.fs_emp_doj
        with transaction.atomic():
            super().perform_update(serializer)
            on_doj_changed(serializer.instance, old_doj, serializer.instance.fs_emp_doj, self._current_user_id(self.request))

    @action(detail=True, methods=["post", "delete"], url_path="photo")
    def upload_photo(self, request, pk=None):
        """POST a picture to set the employee's photo; DELETE clears it. Nothing is ever deleted from disk: every photo is kept as
        fs_emp_photos/<employee id>_<n>.<ext> (n = next free number), and the history log records the old and the new file name."""
        from django.utils import timezone

        instance = self.get_object()
        old = instance.fs_emp_photo_path or ""
        if request.method == "DELETE":
            new = None
        else:
            f = request.FILES.get("file")
            if not f:
                return Response({"error": "file is required"}, status=400)
            seq = next_sequence("fs_emp_photos", instance.pk)
            new, error = save_media_file(f, "fs_emp_photos", f"{instance.pk}_{seq}", allowed_extensions=IMAGE_EXTENSIONS, max_size_mb=5)
            if error:
                return Response({"error": error}, status=400)
        instance.fs_emp_photo_path = new
        instance.mod_user_id, instance.mod_dt = self._current_user_id(request), timezone.now()
        instance.save(update_fields=["fs_emp_photo_path", "mod_user_id", "mod_dt"])
        _audit.record_action(
            request, "update", self.entity_key, instance.pk, self.label_for(instance),
            {"fs_emp_photo_path": {"old": old or None, "new": new}}, target=instance,
        )
        return Response(self.get_serializer(instance).data)


    @action(detail=True, methods=["post", "delete"], url_path="resume")
    def upload_resume(self, request, pk=None):
        """POST a resume (pdf, word, rtf or a picture, up to 10 MB) to set the employee's resume; DELETE clears it. Nothing is ever deleted from disk: every upload is kept as
        fs_emp_resume/<name>_resume_<mmyy>.<ext>, and the history log records the old and the new file name."""
        from django.utils import timezone

        instance = self.get_object()
        old = instance.dms_path_resume or ""
        if request.method == "DELETE":
            new = None
        else:
            f = request.FILES.get("file")
            if not f:
                return Response({"error": "file is required"}, status=400)
            new, error = save_media_file(f, "fs_emp_resume", resume_stem(str(instance), "fs_emp_resume"), allowed_extensions=RESUME_EXTENSIONS, max_size_mb=10)
            if error:
                return Response({"error": error}, status=400)
        instance.dms_path_resume = new
        instance.mod_user_id, instance.mod_dt = self._current_user_id(request), timezone.now()
        instance.save(update_fields=["dms_path_resume", "mod_user_id", "mod_dt"])
        _audit.record_action(
            request, "update", self.entity_key, instance.pk, self.label_for(instance),
            {"dms_path_resume": {"old": old or None, "new": new}}, target=instance,
        )
        return Response(self.get_serializer(instance).data)


class FsEmpCurStatusViewSet(BaseMasterViewSet):
    """Current status of an FS employee. Unlike most masters the table has
    only mod_ columns (no cr_), so create/update stamp differently."""

    queryset = FsEmpCurStatus.objects.select_related(
        "fs_emp", "fs_category", "rank", "emp_type", "serv_type", "serv_subtype", "rig"
    ).all()
    serializer_class = FsEmpCurStatusSerializer
    entity_key = "masters.fs_emp_cur_status"
    active_field = "fs_emp_active"
    filterable_fields = ["fs_category", "rank", "rig", "emp_type", "serv_type"]
    search_fields = ["fs_emp__fs_emp_fname", "fs_emp__fs_emp_lname", "rank__rank_name", "rig__rig_name"]
    _fs_name = (("fs_emp__fs_emp_fname", "fs_emp__fs_emp_mname", "fs_emp__fs_emp_lname"), _join_names)
    export_computed = {"full_name": _fs_name, "fs_emp_name": _fs_name}
    export_value_fns = {"fs_emp_active": lambda v: "Y" if v == "Y" else "N"}

    def get_queryset(self):
        qs = self._apply_filterable_fields(self._apply_active_filter(self.queryset))
        if self.request.query_params.get("ordering") == "-name":
            return qs.order_by("-fs_emp__fs_emp_lname", "-fs_emp__fs_emp_fname", "-pk")
        return qs.order_by("fs_emp__fs_emp_lname", "fs_emp__fs_emp_fname", "pk")

    def label_for(self, instance):
        return str(instance.fs_emp)

    def perform_create(self, serializer):
        instance = serializer.save()
        changes = {k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")}
        _audit.record_action(
            self.request, "create", self.entity_key, instance.pk, self.label_for(instance), changes or None, target=instance
        )

    def perform_update(self, serializer):
        from django.utils import timezone

        old = self._snapshot(serializer.instance)
        instance = serializer.save(mod_user_id=self._current_user_id(self.request), mod_dt=timezone.now().date())
        _audit.record_action(
            self.request, "update", self.entity_key, instance.pk, self.label_for(instance),
            self._diff(old, self._snapshot(instance)) or None, target=instance,
        )


class RankClassificationViewSet(BaseMasterViewSet):
    queryset = RankClassification.objects.select_related("rank").all()
    serializer_class = RankClassificationSerializer
    entity_key = "masters.rank_classification"
    filterable_fields = ["rank_class"]
    search_fields = ["rank__rank_name"]

    def get_queryset(self):
        qs = self._apply_filterable_fields(self.queryset)
        ordering = self.request.query_params.get("ordering")
        if ordering == "-name":
            return qs.order_by("-rank__rank_name")
        return qs.order_by("rank__rank_name")

    def label_for(self, instance):
        return f"{instance.rank.rank_name} — {instance.get_rank_class_display()}"


class MstEmpNatureViewSet(BaseMasterViewSet):
    queryset = MstEmpNature.objects.all()
    serializer_class = MstEmpNatureSerializer
    entity_key = "masters.emp_natures"
    name_field = "emp_nature_name"
    reference_checks = [("emp_types", "Emp Types")]
    search_fields = ["emp_nature_name"]


class MstEmpTypeViewSet(BaseMasterViewSet):
    queryset = MstEmpType.objects.select_related("emp_nature", "currency").all()
    serializer_class = MstEmpTypeSerializer
    entity_key = "masters.emp_types"
    name_field = "emp_type_name"
    reference_checks = [("nationality_mappings", "Nationality To Emp Type Mapping")]
    search_fields = ["emp_type_name"]


class NationalityToEmpTypeMappingViewSet(BaseMasterViewSet):
    queryset = NationalityToEmpTypeMapping.objects.select_related("fs_category", "emp_type").all()
    serializer_class = NationalityToEmpTypeMappingSerializer
    entity_key = "masters.nationality_to_emp_type_mapping"
    active_field = "active"
    search_fields = ["fs_category__fs_category_name", "emp_type__emp_type_name"]

    def get_queryset(self):
        return self._apply_active_filter(self.queryset).order_by("fs_category__fs_category_name", "nationality")

    def label_for(self, instance):
        return f"{instance.fs_category.fs_category_name} — {instance.nationality} — {instance.emp_type.emp_type_name}"


class CrewChangeRelieverMappingViewSet(BaseMasterViewSet):
    queryset = CrewChangeRelieverMapping.objects.select_related("fs_category", "rank", "reliever_rank").all()
    serializer_class = CrewChangeRelieverMappingSerializer
    entity_key = "masters.crew_change_reliever_mapping"
    active_field = "active"
    search_fields = ["rank__rank_name", "reliever_rank__rank_name"]

    def get_queryset(self):
        return self._apply_active_filter(self.queryset).order_by("rank__rank_name")

    def label_for(self, instance):
        return f"{instance.rank.rank_name} — {instance.reliever_rank.rank_name}"


class MstWorkgroupViewSet(BaseMasterViewSet):
    """No dedicated nav page yet — reachable only as a dropdown source for
    Workgroup To Indicator Type Mapping and via direct API access."""

    queryset = MstWorkgroup.objects.all()
    serializer_class = MstWorkgroupSerializer
    entity_key = "masters.workgroups"
    name_field = "workgroup_name"
    reference_checks = [("indicator_type_mappings", "Workgroup To Indicator Type Mapping")]
    search_fields = ["workgroup_name"]


class WkgrpIndicatorTypeMappingViewSet(BaseMasterViewSet):
    queryset = WkgrpIndicatorTypeMapping.objects.select_related("workgroup", "indicator_type").all()
    serializer_class = WkgrpIndicatorTypeMappingSerializer
    entity_key = "masters.wkgrp_indicator_type_mapping"
    search_fields = ["workgroup__workgroup_name", "indicator_type__indicator_type_name"]

    def get_queryset(self):
        return self.queryset.order_by("workgroup__workgroup_name", "indicator_type__indicator_type_name")

    def label_for(self, instance):
        return f"{instance.workgroup.workgroup_name} — {instance.indicator_type.indicator_type_name}"


class MstOrganisationalGrpViewSet(BaseMasterViewSet):
    """No dedicated nav page yet — reachable only as a dropdown source for
    Company and via direct API access."""

    queryset = MstOrganisationalGrp.objects.all()
    serializer_class = MstOrganisationalGrpSerializer
    entity_key = "masters.organisational_grps"
    name_field = "organisational_grp_name"
    reference_checks = [("companies", "Companies")]
    search_fields = ["organisational_grp_name"]


class MstFinancialYearViewSet(BaseMasterViewSet):
    queryset = MstFinancialYear.objects.all()
    serializer_class = MstFinancialYearSerializer
    entity_key = "masters.financial_years"
    name_field = "fin_year_text"
    reference_checks = [("incidents", "Incidents")]
    search_fields = ["fin_year_text", "fin_year_subtext", "assessment_year"]

    def get_queryset(self):
        qs = self.queryset
        ordering = self.request.query_params.get("ordering")
        if ordering in ("name", "-name"):
            return qs.order_by(f"-{self.name_field}" if ordering.startswith("-") else self.name_field)
        return qs.order_by("-fin_year_from")


class MstBusinessGrpViewSet(BaseMasterViewSet):
    """No dedicated nav page yet — reachable only as a dropdown source for
    Company and via direct API access."""

    queryset = MstBusinessGrp.objects.select_related("parent_business_grp").all()
    serializer_class = MstBusinessGrpSerializer
    entity_key = "masters.business_grps"
    name_field = "business_grp_name"
    active_field = "business_grp_active"
    reference_checks = [("companies", "Companies"), ("children", "Business Groups")]
    search_fields = ["business_grp_name", "business_grp_abrv"]


class MstCompanyViewSet(BaseMasterViewSet):
    """No dedicated nav page yet — reachable only as a dropdown source for
    Cost Centre To Company Mapping and via direct API access."""

    queryset = MstCompany.objects.select_related(
        "organisational_grp", "business_grp", "parent_company", "country", "currency"
    ).all()
    serializer_class = MstCompanySerializer
    entity_key = "masters.companies"
    name_field = "company_name"
    active_field = "company_active"
    reference_checks = [
        ("cost_centre_mappings", "Cost Centre To Company Mapping"),
        ("subsidiaries", "Companies"),
        ("location_mappings", "Company To Location Mapping"),
        ("rig_site_mappings", "Rig Site Mapping"),
        ("owned_it_assets", "IT Assets (Owned)"),
        ("held_it_assets", "IT Assets (Current Holder)"),
        ("it_asset_holdings", "IT Asset Holders"),
    ]
    search_fields = ["company_name", "company_abrv", "company_code"]

    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("owns_rigs") == "1":
            # only the companies that own a rig (an open Cost Centre To Company Mapping on a cost centre of a rig): the ones the per-company mails
            # (Drilling Info Status) are made for
            qs = qs.filter(cost_centre_mappings__mapping_to__isnull=True, cost_centre_mappings__cost_centre__rig__isnull=False).distinct()
        return qs


class CostCentreToCompanyMappingViewSet(BaseMasterViewSet):
    queryset = CostCentreToCompanyMapping.objects.select_related("company", "cost_centre").all()
    serializer_class = CostCentreToCompanyMappingSerializer
    entity_key = "masters.cost_centre_to_company_mapping"
    date_active_field = "mapping_to"
    search_fields = ["company__company_name", "cost_centre__cost_centre_name"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by("-company__company_name" if ordering == "-name" else "company__company_name")

    def label_for(self, instance):
        return f"{instance.company.company_name} — {instance.cost_centre.cost_centre_name}"


class CompanyToLocationMappingViewSet(BaseMasterViewSet):
    queryset = CompanyToLocationMapping.objects.select_related("company", "company_loc").all()
    serializer_class = CompanyToLocationMappingSerializer
    entity_key = "masters.company_to_location_mapping"
    active_field = "company_loc_mapp_active"
    search_fields = ["company__company_name", "company_loc__company_loc_name"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by("-company__company_name" if ordering == "-name" else "company__company_name")

    def label_for(self, instance):
        return f"{instance.company.company_name} — {instance.company_loc.company_loc_name}"


class RigSiteMappingViewSet(BaseMasterViewSet):
    queryset = RigSiteMapping.objects.select_related(
        "rig", "company", "location", "contact_fs_emp_1", "contact_fs_emp_2"
    ).all()
    serializer_class = RigSiteMappingSerializer
    entity_key = "masters.rig_site_mapping"
    date_active_field = "site_to"
    # The Offer Letter page picks a rig (a site mapping row) and takes the company and camp office from it. A mapping has no single name column.
    lookup_force = True
    lookup_fields = ("display_name", "camp_office_addr", "contact_tel_no_1")
    search_fields = ["rig__rig_name", "company__company_name", "camp_office_addr"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by("-rig__rig_name" if ordering == "-name" else "rig__rig_name")

    def label_for(self, instance):
        return f"{instance.rig.rig_name} — {instance.company.company_name}"


class MstCrewGrpViewSet(BaseMasterViewSet):
    """Rig Crew Groups (legacy Mst_Crew_Grp). No delete, as in legacy: people and crew-change rotations point at a group."""

    queryset = MstCrewGrp.objects.select_related("rig").all()
    serializer_class = MstCrewGrpSerializer
    entity_key = "masters.crew_groups"
    name_field = "crew_grp_name"
    filterable_fields = ["hitch"]
    search_fields = ["crew_grp_name", "rig__rig_name"]

    def get_queryset(self):
        from django.db.models import Count, OuterRef, Subquery
        from django.utils import timezone

        from hr.models import CrewGrpDtl

        today = timezone.now().date()
        members = (
            CrewGrpDtl.objects.filter(crew_grp_id=OuterRef("pk"), crew_grp_from__lte=today)
            .filter(Q(crew_grp_to__isnull=True) | Q(crew_grp_to__gte=today))
            .order_by()
            .values("crew_grp_id")
            .annotate(n=Count("pk"))
            .values("n")
        )
        qs = self._apply_filterable_fields(self.queryset).annotate(member_count=Coalesce(Subquery(members), 0))
        rig = self.request.query_params.get("rig")
        if rig and rig.isdigit():
            qs = qs.filter(rig_id=rig)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by("-rig__rig_name" if ordering == "-name" else "rig__rig_name", "crew_grp_name")

    def label_for(self, instance):
        return f"{instance.rig.rig_name} · {instance.crew_grp_name}"

    def destroy(self, request, *args, **kwargs):
        return Response({"error": "A crew group can't be deleted: people and crew-change rotations refer to it."}, status=400)


class RigCrewExceptionViewSet(BaseMasterViewSet):
    queryset = RigCrewException.objects.select_related("fs_category", "emp_type", "rank", "fs_emp").all()
    serializer_class = RigCrewExceptionSerializer
    entity_key = "masters.rig_crew_exceptions"
    date_active_field = "exception_to"
    search_fields = ["fs_category__fs_category_name", "rank__rank_name", "emp_type__emp_type_name"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by(
            "-fs_category__fs_category_name" if ordering == "-name" else "fs_category__fs_category_name"
        )

    def label_for(self, instance):
        return str(instance)


class CrewScheduleExceptionViewSet(BaseMasterViewSet):
    queryset = CrewScheduleException.objects.select_related("fs_category", "emp_type", "rank", "fs_emp").all()
    serializer_class = CrewScheduleExceptionSerializer
    entity_key = "masters.crew_schedule_exceptions"
    date_active_field = "exception_to"
    search_fields = ["fs_category__fs_category_name", "rank__rank_name", "emp_type__emp_type_name"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by(
            "-fs_category__fs_category_name" if ordering == "-name" else "fs_category__fs_category_name"
        )

    def label_for(self, instance):
        return str(instance)


# ── Project masters ──────────────────────────────────────────────────────────


class MstContinentViewSet(BaseMasterViewSet):
    queryset = MstContinent.objects.all()
    serializer_class = MstContinentSerializer
    entity_key = "masters.continents"
    name_field = "continent_name"
    reference_checks = [("countries", "Countries")]
    search_fields = ["continent_name"]


class MstCountryViewSet(BaseMasterViewSet):
    queryset = MstCountry.objects.select_related("continent").all()
    serializer_class = MstCountrySerializer
    entity_key = "masters.countries"
    active_field = "country_active"
    name_field = "country_name"
    reference_checks = [("states", "Country States"), ("locations", "Locations"), ("operators", "Operators")]
    search_fields = ["country_name", "country_known_name", "country_iso_cd"]


class MstCountryStateViewSet(BaseMasterViewSet):
    queryset = MstCountryState.objects.select_related("country").all()
    serializer_class = MstCountryStateSerializer
    entity_key = "masters.country_states"
    active_field = "country_state_active"
    name_field = "country_state_name"
    reference_checks = [("locations", "Locations")]
    search_fields = ["country_state_name", "country_state_abrv"]


class MstVesselDeptViewSet(BaseMasterViewSet):
    queryset = MstVesselDept.objects.all()
    serializer_class = MstVesselDeptSerializer
    entity_key = "masters.vessel_depts"
    name_field = "vessel_dept_name"
    reference_checks = [("ranks", "Ranks"), ("hazard_cards", "Hazard Cards")]
    search_fields = ["vessel_dept_name"]


class MstLocationViewSet(BaseMasterViewSet):
    """GET supports ?country=<id> so a form can narrow the Location picker
    to whatever Country was picked first (e.g. Operators)."""

    queryset = MstLocation.objects.select_related("country", "country_state").all()
    serializer_class = MstLocationSerializer
    entity_key = "masters.locations"
    active_field = "location_active"
    name_field = "location_name"
    reference_checks = [
        ("cert_institutes", "Cert Institutes"),
        ("operators", "Operators"),
        ("cost_centres", "Cost Centres"),
        ("company_locations", "Company Locations"),
        ("projectcontract_set", "Project Contracts"),
    ]
    search_fields = ["location_name"]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        country_id = self.request.query_params.get("country")
        if country_id:
            qs = qs.filter(country_id=country_id)
        ordering = self.request.query_params.get("ordering")
        return qs.order_by(f"-{self.name_field}" if ordering == "-name" else self.name_field)


class MstCurrencyViewSet(LookupOnlyReadMixin, viewsets.ReadOnlyModelViewSet):
    queryset = MstCurrency.objects.filter(currency_active="Y").order_by("currency_name")
    serializer_class = MstCurrencySerializer
    lookup_entity = "lookup.currencies"
    search_fields = ["currency_name", "currency_abrv"]


class MstDrillingRateViewSet(BaseMasterViewSet):
    """Doubles as a full CRUD master (its own admin page, per legacy) and a
    dropdown source for Project Drilling Rates' Rate Type picker."""

    queryset = MstDrillingRate.objects.all()
    serializer_class = MstDrillingRateSerializer
    entity_key = "masters.drilling_rates"
    name_field = "rate_code"
    active_field = "rate_active"
    reference_checks = [("rate_usages", "Project Drilling Rates")]
    search_fields = ["rate_code", "rate_description"]


class ProjectContractViewSet(BaseMasterViewSet):
    """Real header+detail master — Rig assignments (below) live under one
    contract at a time, so this gets its own editor page instead of the
    generic single-table masters page."""

    # A plain string prefetch_related("lines") only avoids the N+1 of
    # fetching each contract's lines — it does nothing for a line's own
    # `rig` FK, which ProjectContractDtlSerializer.rig_name reads. Without
    # this, every single line row (78 in dev) fires its own query for its
    # rig, on top of the one query the plain-string prefetch already saved.
    queryset = ProjectContract.objects.select_related("location", "operator").prefetch_related(
        Prefetch("lines", queryset=ProjectContractDtl.objects.select_related("rig"))
    )
    serializer_class = ProjectContractSerializer
    entity_key = "masters.project_contract"
    name_field = "prj_contract_no"
    # Rig assignments and drilling rates are this contract's own detail
    # lines (CASCADE), not other masters referencing it — deleting a
    # contract is meant to take them with it, same as Job Descriptions'
    # header/detail relationship, not be blocked by them.
    search_fields = ["prj_contract_no", "prj_short_name", "location__location_name", "operator__operator_name"]

    def get_queryset(self):
        qs = self.queryset
        operator_id = self.request.query_params.get("operator")
        status = self.request.query_params.get("status")
        if operator_id:
            qs = qs.filter(operator_id=operator_id)
        if status == "active":
            qs = qs.filter(prj_end_dt__isnull=True)
        elif status == "closed":
            qs = qs.filter(prj_end_dt__isnull=False)
        ordering = self.request.query_params.get("ordering")
        if ordering in ("name", "-name"):
            return qs.order_by(f"-{self.name_field}" if ordering.startswith("-") else self.name_field)
        return qs.order_by("-prj_start_dt")

    def label_for(self, instance):
        return instance.prj_contract_no


class ProjectContractDtlViewSet(BaseMasterViewSet):
    """Rig lines under one contract. GET supports ?contract=<id> — the
    editor always works one contract at a time."""

    queryset = ProjectContractDtl.objects.select_related("rig", "contract")
    serializer_class = ProjectContractDtlSerializer
    entity_key = "masters.project_contract"
    lookup = False  # private rows: never offered as a dropdown source to people without View rights on this master
    name_field = "rig_active_from"

    def get_queryset(self):
        qs = self.queryset
        contract_id = self.request.query_params.get("contract")
        if contract_id:
            qs = qs.filter(contract_id=contract_id)
        return qs.order_by("rig_active_from")

    def label_for(self, instance):
        return f"{instance.contract.prj_contract_no} — {instance.rig.rig_name}"


class ProjectDrillingRateViewSet(BaseMasterViewSet):
    """Rates for one (contract, rig) pair are managed together as a small
    table — the editor always works one pair at a time. GET supports
    ?contract=<id>&rig=<id> to scope the list."""

    queryset = ProjectDrillingRate.objects.select_related("drilling_rate", "contract", "rig", "currency")
    serializer_class = ProjectDrillingRateSerializer
    entity_key = "masters.project_drilling_rates"
    # The Drilling Report form's Rate picker reads this by contract and rig. Anyone entering a report needs the rate
    # codes, not the amounts, so lookups return ids, foreign keys and derived names only.
    lookup_force = True
    search_fields = ["contract__prj_contract_no", "rig__rig_name", "drilling_rate__rate_code"]

    # "Hardcoded IDS" per Drilling Report's own legacy note (same two SQL
    # blocks the doc gave for Drilling Information's Rig Move Rate Type,
    # reused here for the Ops grid's own Rate picker): ILM is a fixed id
    # list, non-ILM is everything else that's still active.
    _ILM_RATE_IDS = {6, 18, 7, 8, 2, 21}
    _ILM_EXCLUDE_IDS = {6, 18, 7, 8}

    def get_queryset(self):
        qs = self.queryset
        contract_id = self.request.query_params.get("contract")
        rig_id = self.request.query_params.get("rig")
        if contract_id:
            qs = qs.filter(contract_id=contract_id)
        if rig_id:
            qs = qs.filter(rig_id=rig_id)
        ilm = self.request.query_params.get("ilm")
        if ilm == "1":
            from .rate_classes import added_standby_ids

            qs = qs.filter(drilling_rate_id__in=self._ILM_RATE_IDS | added_standby_ids())  # R2-A / B / C ... go where R2 goes
        elif ilm == "0":
            qs = qs.exclude(drilling_rate_id__in=self._ILM_EXCLUDE_IDS).filter(drilling_rate__rate_active="Y")
        return qs.order_by("-contract__prj_start_dt", "drilling_rate__rate_code")

    def label_for(self, instance):
        return f"{instance.contract.prj_contract_no} — {instance.rig.rig_name} — {instance.drilling_rate.rate_code}"


# ── Drilling masters ──────────────────────────────────────────────────────────


class MstDrillingOperationViewSet(BaseMasterViewSet):
    queryset = MstDrillingOperation.objects.all()
    serializer_class = MstDrillingOperationSerializer
    entity_key = "masters.drilling_operations"
    name_field = "drilling_ops_name"
    lookup_fields = ("drilling_ops_code_no", "display_label")  # the Drilling Report's Operation dropdown shows "6. Trips"
    search_fields = ["drilling_ops_name", "drilling_ops_code_no"]

    def get_queryset(self):
        qs = self._apply_filterable_fields(self._apply_active_filter(self.queryset))
        ordering = self.request.query_params.get("ordering")
        if ordering == "name":
            return qs.order_by("drilling_ops_name")
        return qs.order_by("-drilling_ops_code_no" if ordering == "-code" else "drilling_ops_code_no")  # by number, as the legacy list was

    @action(detail=False, methods=["get"], url_path="check-code")
    def check_code(self, request):
        """Is this Code No already taken by another operation, and if so,
        what's the next free one — backs the frontend's debounced amber-banner
        check on the Code No field."""
        raw = request.query_params.get("code", "")
        if not raw.lstrip("-").isdigit():
            return Response({"taken": False, "suggestion": None})
        code = int(raw)
        qs = self.queryset.filter(drilling_ops_code_no=code)
        exclude_id = request.query_params.get("exclude")
        if exclude_id:
            qs = qs.exclude(pk=exclude_id)
        taken = qs.exists()
        suggestion = None
        if taken:
            used = set(self.queryset.values_list("drilling_ops_code_no", flat=True))
            candidate = code + 1
            while candidate in used:
                candidate += 1
            suggestion = candidate
        return Response({"taken": taken, "suggestion": suggestion})


class MstDrillingSectionViewSet(BaseMasterViewSet):
    queryset = MstDrillingSection.objects.all()
    serializer_class = MstDrillingSectionSerializer
    entity_key = "masters.drilling_sections"
    name_field = "drilling_section_name"
    search_fields = ["drilling_section_name"]


class MstDrillingWorkShiftViewSet(BaseMasterViewSet):
    """Shift timings for one (contract, rig) pair are managed together as a
    small table — same workflow as ProjectDrillingRateViewSet. GET supports
    ?contract=<id>&rig=<id> to scope the list."""

    queryset = MstDrillingWorkShift.objects.select_related("contract", "rig")
    serializer_class = MstDrillingWorkShiftSerializer
    entity_key = "masters.drilling_work_shift"
    search_fields = ["rig__rig_name", "contract__prj_contract_no"]

    def get_queryset(self):
        qs = self.queryset
        contract_id = self.request.query_params.get("contract")
        rig_id = self.request.query_params.get("rig")
        if contract_id:
            qs = qs.filter(contract_id=contract_id)
        if rig_id:
            qs = qs.filter(rig_id=rig_id)
        return qs.order_by("work_shift")

    def label_for(self, instance):
        return f"{instance.rig.rig_name} — {instance.get_work_shift_display()}"


class MstItAssetTypeViewSet(BaseMasterViewSet):
    """No dedicated nav page — reachable only as a dropdown source (derived
    read-only on the IT Assets form) and via direct API access."""

    queryset = MstItAssetType.objects.all()
    serializer_class = MstItAssetTypeSerializer
    entity_key = "masters.it_asset_types"
    name_field = "it_asset_type_name"
    reference_checks = [("subtypes", "IT Asset Subtypes"), ("assets", "IT Assets")]
    search_fields = ["it_asset_type_name"]


class MstItAssetSubtypeViewSet(BaseMasterViewSet):
    """No dedicated nav page — reachable only as a dropdown source (derived
    read-only on the IT Assets form) and via direct API access."""

    queryset = MstItAssetSubtype.objects.select_related("it_asset_type").all()
    serializer_class = MstItAssetSubtypeSerializer
    entity_key = "masters.it_asset_subtypes"
    name_field = "it_asset_subtype_name"
    reference_checks = [("models", "IT Asset Models"), ("assets", "IT Assets")]
    search_fields = ["it_asset_subtype_name"]


class MstItAssetMfgViewSet(BaseMasterViewSet):
    """No dedicated nav page — reachable only as a dropdown source (derived
    read-only on the IT Assets form) and via direct API access."""

    queryset = MstItAssetMfg.objects.all()
    serializer_class = MstItAssetMfgSerializer
    entity_key = "masters.it_asset_mfgs"
    name_field = "it_asset_mfg_name"
    active_field = "it_asset_mfg_active"
    reference_checks = [("models", "IT Asset Models"), ("assets", "IT Assets")]
    search_fields = ["it_asset_mfg_name"]


class MstItAssetModelViewSet(BaseMasterViewSet):
    """Reachable as the IT Assets form's Model search (which derives
    Subtype/Type/Manufacturer from the picked row) and via direct API
    access. Also supports narrowing the other way: the IT Assets form lets
    Manufacturer/Type/Subtype be picked first to filter this list down via
    ?mfg=/?type=/?subtype=, before Model is even opened."""

    queryset = MstItAssetModel.objects.select_related(
        "it_asset_mfg", "it_asset_subtype", "it_asset_subtype__it_asset_type"
    ).all()
    serializer_class = MstItAssetModelSerializer
    entity_key = "masters.it_asset_models"
    name_field = "it_asset_model_name"
    active_field = "it_asset_model_active"
    reference_checks = [("assets", "IT Assets")]
    search_fields = ["it_asset_model_name"]

    def get_queryset(self):
        qs = super().get_queryset()
        mfg_id = self.request.query_params.get("mfg")
        if mfg_id:
            qs = qs.filter(it_asset_mfg_id=mfg_id)
        subtype_id = self.request.query_params.get("subtype")
        if subtype_id:
            qs = qs.filter(it_asset_subtype_id=subtype_id)
        type_id = self.request.query_params.get("type")
        if type_id:
            qs = qs.filter(it_asset_subtype__it_asset_type_id=type_id)
        return qs


class MstxVendorViewSet(BaseMasterViewSet):
    """No dedicated nav page yet — reachable as the IT Assets form's Vendor
    search and via direct API access."""

    queryset = MstxVendor.objects.select_related("vendor_type", "country", "currency").all()
    serializer_class = MstxVendorSerializer
    entity_key = "masters.vendors"
    name_field = "vendor_name"
    active_field = "vendor_active"
    reference_checks = [("it_assets", "IT Assets")]
    search_fields = ["vendor_name"]


class MstVendorTypeViewSet(BaseMasterViewSet):
    queryset = MstVendorType.objects.all()
    serializer_class = MstVendorTypeSerializer
    entity_key = "masters.vendor_types"
    name_field = "vendor_type_name"
    reference_checks = [("vendors", "Vendors")]
    search_fields = ["vendor_type_name"]


class MstItAccessoryViewSet(BaseMasterViewSet):
    queryset = MstItAccessory.objects.all()
    serializer_class = MstItAccessorySerializer
    entity_key = "masters.it_accessories"
    name_field = "it_accessory_name"
    active_field = "it_accessory_active"
    reference_checks = [("holders", "IT Accessory Holders")]
    search_fields = ["it_accessory_name"]


class ItAccessoryHolderViewSet(BaseMasterViewSet):
    """Standalone accessory holder record — not linked to a specific
    Mst_IT_Asset row, straight copy of legacy it_IT_Accessory_Holder."""

    queryset = ItAccessoryHolder.objects.select_related("it_accessory", "it_asset_mfg")
    serializer_class = ItAccessoryHolderSerializer
    entity_key = "it_asset.it_accessory_holders"
    name_field = "it_accessory_holder_id"
    date_active_field = "it_accessory_holder_to"
    reference_checks = []
    search_fields = [
        "it_accessory__it_accessory_name", "it_accessory_holder_name",
        "it_accessory_sr_no",
    ]

    def get_queryset(self):
        qs = self._apply_active_filter(self.queryset)
        accessory = self.request.query_params.get("it_accessory")
        if accessory:
            qs = qs.filter(it_accessory_id=accessory)
        return qs.order_by("-it_accessory_holder_from")

    def label_for(self, instance):
        return f"{instance.it_accessory} — {instance.it_accessory_holder_name or '—'}"


IT_ASSET_ORDERING_FIELDS = {
    "sr_no": "it_asset_sr_no",
    "model": "it_asset_model__it_asset_model_name",
    "asset_tag": "it_asset_tag",
    "mfg": "it_asset_mfg__it_asset_mfg_name",
    "own_company": "own_company__company_name",
    "cur_company": "cur_company__company_name",
    "pur_dt": "it_asset_pur_dt",
}


def _parse_action_date(request):
    """Mark as Scrap / Mark as Lost / Remove Assignment / Reassign all take
    an optional `action_date` (default: today) so a past or future-dated
    record can be entered, not just "right now". Returns None on a missing
    or unparseable value's caller-visible sentinel: missing -> today,
    invalid -> None (caller turns that into a 400)."""
    from django.utils import timezone
    from django.utils.dateparse import parse_date

    raw = request.data.get("action_date")
    if not raw:
        return timezone.now().date()
    return parse_date(raw)


def _close_datetime_for(action_date):
    """it_asset_holder_to is a DateTimeField specifically so a *today*
    close is unambiguous the instant it happens (see the model's note) —
    so today keeps that exact-moment precision, while a backdated or
    future-dated close uses that day's last moment, the same convention
    used when an end date is typed into the holder edit form."""
    from django.utils import timezone

    if action_date == timezone.now().date():
        return timezone.now()
    return datetime.datetime.combine(action_date, datetime.time(23, 59, 59))


class MstItAssetViewSet(BaseMasterViewSet):
    """Listed as a reports-style table (not the generic masters drawer —
    too many fields for that) with its own list page driving ?search=,
    ?active=, ?holder_type=, ?allocated=(Y|N|S|L — S is Scrap, L is Lost),
    ?own_company=, ?it_asset_type=, ?it_asset_subtype=, ?it_asset_mfg=,
    ?warranty_status=(expired|expiring_soon|valid|no_data — expiring_soon is
    <=90 days out, matching the IT Asset Overview dashboard's own bucket),
    ?pur_year= (exact it_asset_pur_dt year) and ?ordering= (one of
    sr_no/model/asset_tag/mfg/own_company/cur_company/pur_dt, prefix '-' to
    reverse). warranty_status/pur_year exist mainly so the dashboard's charts
    and quick-action buttons can deep-link here with the matching slice
    already applied."""

    queryset = MstItAsset.objects.select_related(
        "it_asset_model", "it_asset_type", "it_asset_subtype", "it_asset_mfg",
        "own_company", "cur_company", "vendor",
    ).all()
    serializer_class = MstItAssetSerializer
    entity_key = "it_asset.it_assets"
    # Picked from in the IT Asset Holder form.
    lookup_strict = True
    lookup_fields = ('it_asset_id', 'it_asset_sr_no', 'it_asset_tag', 'it_asset_sap_code', 'it_asset_model_name', 'it_asset_subtype_name', 'it_asset_mfg_name', 'it_asset_active', 'own_company_name')
    name_field = "it_asset_sr_no"
    reference_checks = [("holders", "IT Asset Holders")]
    search_fields = ["it_asset_sr_no", "it_asset_tag", "it_asset_sap_code"]

    def get_queryset(self):
        qs = self.queryset
        params = self.request.query_params

        active = params.get("active")
        if active in ("Y", "N"):
            qs = qs.filter(it_asset_active=active)
        holder_type = params.get("holder_type")
        if holder_type:
            qs = qs.filter(it_asset_holder_type=holder_type)
        # `it_asset_allocated` was backfilled from real holder history (was
        # stale — see ItAssetHolderViewSet) and is now kept in sync on every
        # holder create/update/delete, so filtering on it directly is safe
        # and avoids a join on every list request. Scrap and Lost are two
        # further mutually-exclusive buckets on top of it (see
        # mark_scrap/unscrap, mark_lost/unlost) — Unassigned excludes both
        # so none of the three overlap.
        allocated = params.get("allocated")
        if allocated == "Y":
            qs = qs.filter(it_asset_allocated="Y")
        elif allocated == "N":
            qs = qs.filter(
                it_asset_allocated="N", it_asset_scrap_dt__isnull=True, it_asset_lost_dt__isnull=True
            )
        elif allocated == "S":
            qs = qs.filter(it_asset_scrap_dt__isnull=False)
        elif allocated == "L":
            qs = qs.filter(it_asset_lost_dt__isnull=False)
        own_company = params.get("own_company")
        if own_company:
            qs = qs.filter(own_company_id=own_company)
        it_asset_type = params.get("it_asset_type")
        if it_asset_type:
            qs = qs.filter(it_asset_type_id=it_asset_type)
        it_asset_subtype = params.get("it_asset_subtype")
        if it_asset_subtype:
            qs = qs.filter(it_asset_subtype_id=it_asset_subtype)
        it_asset_mfg = params.get("it_asset_mfg")
        if it_asset_mfg:
            qs = qs.filter(it_asset_mfg_id=it_asset_mfg)

        warranty_status = params.get("warranty_status")
        if warranty_status:
            from django.utils import timezone

            today = timezone.now().date()
            soon = today + timezone.timedelta(days=90)
            if warranty_status == "expired":
                qs = qs.filter(it_asset_warranty_upto__lt=today)
            elif warranty_status == "expiring_soon":
                qs = qs.filter(it_asset_warranty_upto__gte=today, it_asset_warranty_upto__lte=soon)
            elif warranty_status == "valid":
                qs = qs.filter(it_asset_warranty_upto__gt=soon)
            elif warranty_status == "no_data":
                qs = qs.filter(it_asset_warranty_upto=None)

        pur_year = params.get("pur_year")
        if pur_year and pur_year.isdigit():
            qs = qs.filter(it_asset_pur_dt__year=int(pur_year))

        ordering = params.get("ordering", "-cr_dt")
        reverse = ordering.startswith("-")
        field = IT_ASSET_ORDERING_FIELDS.get(ordering.lstrip("-"))
        if field:
            qs = qs.order_by(f"-{field}" if reverse else field)
        else:
            qs = qs.order_by("-cr_dt")
        return qs

    def _retire(self, request, dt_field, label, other_dt_field, other_label):
        """Shared body for mark_scrap/mark_lost: close out whatever holder
        row is currently ongoing (as of an optionally backdated/future-dated
        `action_date`) and retire the asset. Scrap and Lost are mutually
        exclusive — trying to mark one while the other is already set is
        rejected rather than silently overwritten."""
        from django.utils import timezone

        asset = self.get_object()
        if getattr(asset, dt_field) is not None:
            return Response({"error": f"Already marked as {label}."}, status=400)
        if getattr(asset, other_dt_field) is not None:
            return Response(
                {"error": f"This asset is marked as {other_label} — unmark it first."}, status=400
            )
        action_date = _parse_action_date(request)
        if action_date is None:
            return Response({"error": "Invalid action_date."}, status=400)
        close_dt = _close_datetime_for(action_date)
        closed = ItAssetHolder.objects.filter(it_asset=asset, it_asset_holder_to__isnull=True).update(
            it_asset_holder_to=close_dt
        )
        old_snapshot = self._snapshot(asset)
        asset.it_asset_active = "N"
        asset.it_asset_allocated = "N"
        setattr(asset, dt_field, action_date)
        asset.mod_user_id = self._current_user_id(request)
        asset.mod_dt = timezone.now()
        asset.save()
        changes = self._diff(old_snapshot, self._snapshot(asset))
        _audit.record_action(
            request, "update", self.entity_key, asset.pk, f"{self.label_for(asset)} (marked {label})", changes or None
        )
        return Response({"closed_holder_rows": closed, **MstItAssetSerializer(asset).data})

    def _unretire(self, request, dt_field, label):
        from django.utils import timezone

        asset = self.get_object()
        if getattr(asset, dt_field) is None:
            return Response({"error": f"This asset isn't marked as {label}."}, status=400)
        old_snapshot = self._snapshot(asset)
        asset.it_asset_active = "Y"
        setattr(asset, dt_field, None)
        asset.mod_user_id = self._current_user_id(request)
        asset.mod_dt = timezone.now()
        asset.save()
        changes = self._diff(old_snapshot, self._snapshot(asset))
        _audit.record_action(
            request, "update", self.entity_key, asset.pk, f"{self.label_for(asset)} (un-{label})", changes or None
        )
        return Response(MstItAssetSerializer(asset).data)

    @action(detail=True, methods=["post"], url_path="mark-scrap")
    def mark_scrap(self, request, pk=None):
        """Replaces the old manual workaround (typing 'SCRAP' into a holder
        row's name and leaving it open) with one real action. Accepts an
        optional `action_date` (default: today) in the POST body to
        backdate or future-date the record."""
        return self._retire(request, "it_asset_scrap_dt", "scrap", "it_asset_lost_dt", "lost")

    @action(detail=True, methods=["post"], url_path="unscrap")
    def unscrap(self, request, pk=None):
        """Reverses Mark as Scrap: brings the asset back into the active
        fleet. Does not reopen the holder row that scrapping closed — it
        stays Unassigned until reassigned through the normal flow."""
        return self._unretire(request, "it_asset_scrap_dt", "scrap")

    @action(detail=True, methods=["post"], url_path="mark-lost")
    def mark_lost(self, request, pk=None):
        """Same as Mark as Scrap but for a device that's gone missing
        rather than been decommissioned — a separate filter bucket. Accepts
        an optional `action_date` (default: today) to backdate/future-date."""
        return self._retire(request, "it_asset_lost_dt", "lost", "it_asset_scrap_dt", "scrap")

    @action(detail=True, methods=["post"], url_path="unlost")
    def unlost(self, request, pk=None):
        """Reverses Mark as Lost (the device turned up) — same shape as
        Unscrap."""
        return self._unretire(request, "it_asset_lost_dt", "lost")


class MstCompanyLocTypeViewSet(LookupOnlyReadMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only lookup for Company Location's Type dropdown — writes go
    through Django admin only (see MstCompanyLocType's docstring), so
    there's no BaseMasterViewSet CRUD here, same pattern as Department."""

    queryset = MstCompanyLocType.objects.filter(company_loc_type_active="Y").order_by("company_loc_type_order")
    serializer_class = MstCompanyLocTypeSerializer
    lookup_entity = "lookup.company_loc_types"
    search_fields = ["company_loc_type_name", "company_loc_type_code"]


class MstCompanyLocOwnershipViewSet(LookupOnlyReadMixin, viewsets.ReadOnlyModelViewSet):
    """Read-only lookup for Company Location's Ownership dropdown — same
    admin-only-writes pattern as MstCompanyLocTypeViewSet above."""

    queryset = MstCompanyLocOwnership.objects.filter(company_loc_ownership_active="Y").order_by(
        "company_loc_ownership_order"
    )
    serializer_class = MstCompanyLocOwnershipSerializer
    lookup_entity = "lookup.company_loc_ownerships"
    search_fields = ["company_loc_ownership_name", "company_loc_ownership_code"]


class MstCompanyLocationViewSet(BaseMasterViewSet):
    """Promoted from a read-only dropdown source to a real delegable master
    (General section) — reads stay open to any authenticated user via
    the lookup rule (any page that picks from it) so the IT Assets/IT Assets Holder forms'
    Location picker keeps working for everyone, same as before; only
    add/edit/delete now go through the real per-user permission grid."""

    queryset = MstCompanyLocation.objects.select_related("location", "country").all()
    serializer_class = MstCompanyLocationSerializer
    entity_key = "masters.company_locations"
    name_field = "company_loc_name"
    active_field = "company_loc_active"
    reference_checks = [("it_assets", "IT Assets"), ("it_asset_holdings", "IT Asset Holders")]
    search_fields = ["company_loc_name", "company_loc_abrv"]


class ItAssetHolderViewSet(BaseMasterViewSet):
    """Reassignment history for one IT Asset — who/where it's currently (or
    was previously) held by. Listed as a reports-style table like IT Assets.
    GET supports ?it_asset=, ?holder_company=, ?own_company=,
    ?it_asset_type=, ?it_asset_subtype=, ?it_asset_mfg=,
    ?status=(ongoing|ended), ?search= (asset sr no/tag/SAP code, holder
    name), and ?ordering=sr_no (prefix '-' to reverse; defaults to legacy's
    ongoing-first sort).

    Legacy's Cr_User_Id/Cr_Dt don't exist on it_IT_Asset_Holder — only
    Mod_User_Id/Mod_Dt — so perform_create is overridden to skip them
    rather than crash on an unknown kwarg."""

    queryset = ItAssetHolder.objects.select_related(
        "it_asset", "it_asset__it_asset_model", "it_asset__it_asset_subtype", "it_asset__it_asset_mfg",
        "it_asset__own_company", "holder_company", "holder_user", "department", "company_loc",
    ).all()
    serializer_class = ItAssetHolderSerializer

    # ItAssetHolderSerializer reads only a handful of columns off each of
    # these 9 joined tables (e.g. 4 out of mst_it_asset's ~30) — plain
    # select_related() always pulls every column of a joined table with no
    # way to narrow it, so profiling this endpoint's list found MySQL
    # returning and Django hydrating full rows of mst_it_asset/mst_company
    # (x2)/mst_employee/mst_user/mst_department/mst_company_location for
    # data nothing downstream reads. .only() narrows the SELECT itself.
    # Scoped to the list action alone (via get_queryset below, not this
    # class-level queryset) — retrieve/update/destroy reuse this same
    # attribute via get_object(), and perform_update's audit diff reads the
    # instance more broadly than the list serializer does, so trimming
    # there risks a deferred-field lazy-load per missing attribute instead
    # of the one-time list win this is meant to be.
    _LIST_ONLY_FIELDS = [
        "it_asset_holder_id", "it_asset", "it_asset_holder_from", "holder_company",
        "holder_user", "department", "company_loc", "holder_name",
        "holder_remark", "vessel_id", "it_asset_holder_to", "mod_user_id", "mod_dt",
        "it_asset__it_asset_sr_no", "it_asset__it_asset_tag", "it_asset__it_asset_sap_code",
        "it_asset__it_asset_active",
        "it_asset__it_asset_model__it_asset_model_name",
        "it_asset__it_asset_subtype__it_asset_subtype_name",
        "it_asset__it_asset_mfg__it_asset_mfg_name",
        "it_asset__own_company__company_name",
        "holder_company__company_name", "holder_company__company_abrv",
        "holder_user__user_name",
        "department__dept_dispname", "department__dept_abrv",
        "company_loc__company_loc_name",
    ]
    entity_key = "it_asset.it_asset_holders"
    # The IT Assets page shows who holds an asset when it is being scrapped or marked lost.
    lookup_strict = True
    lookup_fields = ('it_asset_holder_id', 'it_asset', 'holder_user_name', 'holder_name', 'it_asset_holder_from')
    export_computed = {
        "holder_user_name": (("holder_user_id", "holder_user__user_name"),
                             lambda uid, name: (name or "").strip() if uid else ""),
    }
    name_field = "it_asset_holder_id"
    reference_checks = []
    search_fields = [
        "it_asset__it_asset_sr_no", "it_asset__it_asset_tag", "it_asset__it_asset_sap_code", "holder_name",
        "holder_user__user_name",
    ]

    def get_queryset(self):
        qs = self.queryset
        params = self.request.query_params

        it_asset = params.get("it_asset")
        if it_asset:
            qs = qs.filter(it_asset_id=it_asset)
        holder_company = params.get("holder_company")
        if holder_company:
            qs = qs.filter(holder_company_id=holder_company)
        own_company = params.get("own_company")
        if own_company:
            qs = qs.filter(it_asset__own_company_id=own_company)
        it_asset_type = params.get("it_asset_type")
        if it_asset_type:
            qs = qs.filter(it_asset__it_asset_type_id=it_asset_type)
        it_asset_subtype = params.get("it_asset_subtype")
        if it_asset_subtype:
            qs = qs.filter(it_asset__it_asset_subtype_id=it_asset_subtype)
        it_asset_mfg = params.get("it_asset_mfg")
        if it_asset_mfg:
            qs = qs.filter(it_asset__it_asset_mfg_id=it_asset_mfg)
        # `it_asset_holder_to` is a DateTimeField specifically so this
        # comparison is unambiguous: "ongoing" means no end date, or an end
        # moment still in the future — never "ended earlier today". Remove
        # Assignment / Reassign / Mark as Scrap all close a row by stamping
        # timezone.now(), so a row they closed a second ago is immediately
        # >lte< now and reads as ended, not ongoing-for-the-rest-of-today.
        from django.utils import timezone

        now = timezone.now()
        status = params.get("status")
        if status == "ongoing":
            qs = qs.filter(it_asset_holder_to__isnull=True) | qs.filter(it_asset_holder_to__gt=now)
        elif status == "ended":
            qs = qs.filter(it_asset_holder_to__lte=now)

        if self.action == "list":
            qs = qs.only(*self._LIST_ONLY_FIELDS)

        ordering = params.get("ordering")
        if ordering and ordering.lstrip("-") == "sr_no":
            field = "it_asset__it_asset_sr_no"
            return qs.order_by(f"-{field}" if ordering.startswith("-") else field)

        # Same intent as legacy's ORDER BY ISNULL(To, GETDATE()+50) DESC —
        # ongoing assignments (no end date) sort first, then most-recently
        # ended first.
        # MySQL's own COALESCE(datetime_column, string_literal_param) comes
        # back over the wire typed as a string, not a datetime — even with
        # the fallback wrapped in Value(output_field=DateTimeField()) — so
        # Django's result converter (which trusts the annotation's declared
        # output_field) crashes trying to timezone-convert a str. Wrapping
        # the whole thing in Cast(..., DateTimeField()) forces MySQL to
        # CAST(... AS DATETIME) and actually report the right column type.
        far_future = Value(datetime.datetime(2100, 1, 1), output_field=DateTimeField())
        return qs.annotate(
            _sort_to=Cast(Coalesce("it_asset_holder_to", far_future), output_field=DateTimeField())
        ).order_by("-_sort_to", "-it_asset_holder_from")

    def perform_create(self, serializer):
        instance = serializer.save()
        changes = {
            k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")
        }
        _audit.record_action(
            self.request, "create", self.entity_key, instance.pk, self.label_for(instance), changes or None,
            target=instance,
        )
        self._sync_allocated(instance.it_asset_id)

    def perform_update(self, serializer):
        from django.utils import timezone

        old_snapshot = self._snapshot(serializer.instance)
        uid = self._current_user_id(self.request)
        instance = serializer.save(mod_user_id=uid, mod_dt=timezone.now())
        changes = self._diff(old_snapshot, self._snapshot(instance))
        _audit.record_action(
            self.request, "update", self.entity_key, instance.pk, self.label_for(instance), changes or None,
            target=instance,
        )
        self._sync_allocated(instance.it_asset_id)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        it_asset_id = instance.it_asset_id
        response = super().destroy(request, *args, **kwargs)
        if response.status_code < 400:
            self._sync_allocated(it_asset_id)
        return response

    @action(detail=True, methods=["post"], url_path="remove-assignment")
    def remove_assignment(self, request, pk=None):
        """One-click close: ends this holder row as of an optionally
        backdated/future-dated `action_date` (default: today — and today
        closes at the exact instant, not just "as of today", see
        it_asset_holder_to's DateTimeField note on the model) without
        needing the full edit form, then syncs the asset back to
        Unassigned."""
        from django.utils import timezone

        instance = self.get_object()
        action_date = _parse_action_date(request)
        if action_date is None:
            return Response({"error": "Invalid action_date."}, status=400)
        now = timezone.now()
        if instance.it_asset_holder_to is not None and instance.it_asset_holder_to <= now:
            return Response({"error": "This assignment has already ended."}, status=400)
        old_snapshot = self._snapshot(instance)
        instance.it_asset_holder_to = _close_datetime_for(action_date)
        instance.mod_user_id = self._current_user_id(request)
        instance.mod_dt = timezone.now()
        instance.save()
        changes = self._diff(old_snapshot, self._snapshot(instance))
        _audit.record_action(
            request, "update", self.entity_key, instance.pk, self.label_for(instance), changes or None
        )
        self._sync_allocated(instance.it_asset_id)
        return Response(self.get_serializer(instance).data)

    @action(detail=False, methods=["post"], url_path="reassign")
    def reassign(self, request):
        """Closes whatever holder row is currently ongoing for the given
        asset (if any) — as of the new record's own `it_asset_holder_from`,
        so a backdated/future-dated reassignment closes the old row and
        opens the new one on the same chosen day — and creates the new one
        in the same request, so a reassignment never leaves the asset
        transiently Unassigned between two separate calls."""
        from django.db import transaction
        from django.utils.dateparse import parse_date

        it_asset_id = request.data.get("it_asset")
        if not it_asset_id:
            return Response({"error": "it_asset is required"}, status=400)
        effective_date = parse_date(request.data.get("it_asset_holder_from") or "")
        if not effective_date:
            return Response(
                {"error": "it_asset_holder_from is required and must be a valid date."}, status=400
            )
        with transaction.atomic():
            # Close the ongoing row(s) one by one, so each closure is in the audit trail and can be
            # reverted (a bulk update would change them without leaving any record).
            closing = _close_datetime_for(effective_date)
            for ongoing in ItAssetHolder.objects.filter(it_asset_id=it_asset_id, it_asset_holder_to__isnull=True):
                before = self._snapshot(ongoing)
                ongoing.it_asset_holder_to = closing
                ongoing.save(update_fields=["it_asset_holder_to"])
                _audit.record_action(
                    request, "update", self.entity_key, ongoing.pk, f"{self.label_for(ongoing)} (closed by reassignment)",
                    self._diff(before, self._snapshot(ongoing)) or None, target=ongoing,
                )
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            instance = serializer.save()
            changes = {
                k: {"old": None, "new": v} for k, v in self._snapshot(instance).items() if v not in (None, "")
            }
            _audit.record_action(
                request, "create", self.entity_key, instance.pk, f"{self.label_for(instance)} (reassigned)", changes or None
            )
            self._sync_allocated(instance.it_asset_id)
        return Response(self.get_serializer(instance).data, status=201)

    def _sync_allocated(self, it_asset_id):
        """`it_asset_allocated` is kept as a plain column (not derived live)
        so the IT Assets list can filter on it directly without joining —
        recomputed here on every holder create/update/delete so it never
        drifts from the real ongoing-holder-row truth again."""
        is_assigned = ItAssetHolder.objects.filter(
            it_asset_id=it_asset_id, it_asset_holder_to__isnull=True
        ).exists()
        MstItAsset.objects.filter(it_asset_id=it_asset_id).update(
            it_asset_allocated="Y" if is_assigned else "N"
        )

    def label_for(self, instance):
        if instance.holder_user_id:
            who = instance.holder_user.user_name.strip()
        else:
            who = instance.holder_name or "Common"
        return f"{instance.it_asset.it_asset_sr_no} — {who}"


class RigCertViewSet(BaseMasterViewSet):
    queryset = RigCert.objects.select_related("rig", "buss_cert", "buss_cert_issue_authority").all()
    serializer_class = RigCertSerializer
    entity_key = "qhse.rig_certificates"
    # Picked from in the Rig Certificate Schedule form.
    lookup_strict = True
    lookup_fields = ('rig_cert_id', 'display_name', 'rig_name', 'rig_cert_display')
    search_fields = ["rig__rig_name", "buss_cert__buss_cert_name", "certificate_no"]
    reference_checks = [("schedules", "Rig Certificate Schedule")]

    def get_queryset(self):
        # No plain name_field on this FK-combo row (same as MstInterviewer)
        # — rig__rig_name stands in for "Name" sort, since that's the
        # leading component of display_name, the thing the frontend's
        # A–Z/Z–A toggle sends ?ordering=name/-name for.
        ordering = self.request.query_params.get("ordering")
        if ordering == "-name":
            return self.queryset.order_by("-rig__rig_name", "-cert_date")
        return self.queryset.order_by("rig__rig_name", "-cert_date")

    def label_for(self, instance):
        return str(instance)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx

    @action(detail=False, methods=["post"], url_path="upload-certificate")
    def upload_certificate(self, request):
        """Save an uploaded certificate file under MEDIA_ROOT, named by the
        already-picked Rig's id plus a short random suffix. Legacy names
        this file after the detail row's own id (Buss_Cert_Dtl_Id), but
        that id doesn't exist yet for a record still being created — same
        reasoning as MstInterviewerViewSet.upload_sign, which faces the
        same problem and keys off the already-picked FK instead."""
        import uuid

        rig_id = request.data.get("rig_id")
        f = request.FILES.get("file")
        if not rig_id or not f:
            return Response({"error": "rig_id and file are required"}, status=400)

        rel_path, error = save_media_file(f, "rig_certificates", f"{rig_id}_{uuid.uuid4().hex[:8]}")
        if error:
            return Response({"error": error}, status=400)
        return Response({"path": rel_path, "url": media_url(request, rel_path)})


class RigCertScheduleViewSet(BaseMasterViewSet):
    queryset = RigCertSchedule.objects.select_related("rig_cert", "rig_cert__rig", "rig_cert__buss_cert").all()
    serializer_class = RigCertScheduleSerializer
    entity_key = "qhse.rig_certificate_schedule"
    search_fields = ["rig_cert__rig__rig_name", "rig_cert__certificate_no"]

    def get_queryset(self):
        # Same reasoning as RigCertViewSet.get_queryset — rig_cert__rig__rig_name
        # stands in for "Name" sort here too. The frontend's sort toggle
        # defaults to 'name' and omits ?ordering= entirely in that state
        # (see MasterCrudPage.buildFilterParams), so the no-param case has
        # to mean ascending too, matching the button's own default label.
        ordering = self.request.query_params.get("ordering")
        if ordering == "-name":
            return self.queryset.order_by("-rig_cert__rig__rig_name", "-scheduled_dt")
        return self.queryset.order_by("rig_cert__rig__rig_name", "-scheduled_dt")

    def label_for(self, instance):
        return str(instance)

    def get_serializer_context(self):
        ctx = super().get_serializer_context()
        ctx["request"] = self.request
        return ctx


class MstActivityViewSet(BaseMasterViewSet):
    queryset = MstActivity.objects.all()
    serializer_class = MstActivitySerializer
    entity_key = "qhse.activities"
    # Picked from in the Activity Monitor.
    lookup_strict = True
    lookup_fields = ('activity_id', 'activity_name', 'activity_location', 'activity_active')
    name_field = "activity_name"
    active_field = "activity_active"
    search_fields = ["activity_name"]


# ───────────── Rig Performance masters (the inputs of the daily Rig Performance mail: core/rig_performance_month.py) ─────────────
class DieselPriceViewSet(BaseMasterViewSet):
    """The diesel price per litre by date range. The price of a day is the row that covers it (the latest start when two do)."""

    queryset = DieselPrice.objects.all()
    serializer_class = DieselPriceSerializer
    entity_key = "masters.diesel_prices"
    date_active_field = "valid_to"
    lookup = False  # commercial figures: never offered as a dropdown source
    search_fields = ["note"]

    def get_queryset(self):
        return self._apply_active_filter(self.queryset).order_by("-valid_from", "-price_id")

    def label_for(self, instance):
        return f"{instance.price_per_litre} from {instance.valid_from:%d %b %Y}"


class RigMonthPlanViewSet(BaseMasterViewSet):
    """Per rig and month: the normal days (empty = automatic) and the weights of the normal day's revenue. The planned rig moves (hours) are entered on Reports > Rig Performance > Masters."""

    queryset = RigMonthPlan.objects.select_related("rig")
    serializer_class = RigMonthPlanSerializer
    entity_key = "masters.rig_month_plans"
    lookup = False
    search_fields = ["rig__rig_name", "note"]
    filterable_fields = ["rig"]

    def get_queryset(self):
        return self._apply_filterable_fields(self._apply_active_filter(self.queryset)).order_by("-month", "rig__rig_name")

    def label_for(self, instance):
        return f"{instance.rig.rig_name} {instance.month:%b %Y}"

    def destroy(self, request, *args, **kwargs):
        if self.get_object().closed_on is not None:
            return Response({"detail": "This month is closed: its plan is locked. Reopen it first (Reports > Rig Performance > Masters)."}, status=400)
        return super().destroy(request, *args, **kwargs)


class IlmRateTermViewSet(BaseMasterViewSet):
    """Per rig and project: the kilometres covered by the flat ILM amount, and the price per kilometre beyond."""

    queryset = IlmRateTerm.objects.select_related("rig", "contract")
    serializer_class = IlmRateTermSerializer
    entity_key = "masters.ilm_rate_terms"
    lookup = False
    search_fields = ["rig__rig_name", "contract__prj_contract_no", "note"]
    filterable_fields = ["rig"]

    def get_queryset(self):
        return self._apply_filterable_fields(self._apply_active_filter(self.queryset)).order_by("rig__rig_name", "-contract__prj_start_dt")

    def label_for(self, instance):
        return f"{instance.rig.rig_name} {instance.contract.prj_contract_no}"


class RigToEmailMappingViewSet(BaseMasterViewSet):
    """Who gets an alert's mail for one rig (To / Cc / Bcc, from a date until a date). Private: it holds people's addresses."""

    queryset = RigToEmailMapping.objects.select_related("rig", "user", "alert", "company")
    serializer_class = RigToEmailMappingSerializer
    entity_key = "masters.rig_alert_recipients"
    lookup = False
    date_active_field = "to_dt"  # receiving now = To is blank or not yet passed
    search_fields = ["rig__rig_name", "alert__alert_name", "user__user_name", "user__user_login_id", "user__user_email"]
    filterable_fields = ["rig", "alert"]

    def get_queryset(self):
        return self._apply_filterable_fields(self._apply_active_filter(self.queryset)).order_by("alert__alert_name", "rig__rig_name", "addressee_type", "user__user_name")

    def label_for(self, instance):
        return f"{instance.rig.rig_name if instance.rig_id else 'any rig'} / {instance.alert.alert_name if instance.alert_id else 'any alert'} / {instance.user.user_login_id}"
