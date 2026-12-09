from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .notice_board import NoticeViewSet, live_notices_api
from .birthday_greeting import claim_birthday_greeting
from .banner_assets import asset_detail_api, asset_file_api, assets_api
from . import sero_look, birthday_views, holiday_views, mail_summary_views, report_mail_views, scheduled_mails_views, downtime_views
from .banner_events import BannerEventViewSet, active_banner_api
from . import rig_performance_views, approvals_views, drilling_dtl_views, drilling_views, masters_views, reports_views, views
from .incident_views import (
    IncidentActionViewSet,
    IncidentDetailViewSet,
    IncidentRegisterViewSet,
    IncidentRootCauseViewSet,
)
from .hazard_card_views import HazardCardViewSet as HazardIdCardViewSet
from .hse_drill_record import HseDrillRecordHdrViewSet
from .hse_drill_report import HseDrillReportExportView
from .hse_lagging_indicators import LaggingIndicatorsViewSet
from .hse_leading_indicators import LeadingIndicatorsViewSet
from .corrective_actions import CorrectiveActionViewSet
from .cert_to_rank_mapping import CertToRankMappingViewSet
from .training_log import TrainingLogDtlViewSet, TrainingLogHdrViewSet
from .training_report import TrainingReportCategoriesView, TrainingReportExportView, TrainingReportPreviewView
from .training_org import TrainingOrgDtlViewSet, TrainingOrgHdrViewSet
from .training_group import TrainingGroupDtlViewSet, TrainingGroupHdrViewSet
from .hse_weekly_drill import HseWeeklyDrillDtlViewSet, HseWeeklyDrillHdrViewSet
from .hse_drill_record_children import (
    HseDrillRecordCorrectiveActionViewSet,
    HseDrillRecordEventViewSet,
    HseDrillRecordImprovementViewSet,
    HseDrillRecordObservationViewSet,
)
from .drilling_dashboard import PerformanceDashboardExportView, PerformanceDashboardView
from .rig_utilisation_dashboard import RigUtilisationDashboardView
from .drilling_performance_dashboard import DrillingPerformanceDashboardView
from .compliance_radar import ComplianceDigestView, ComplianceRadarExportView, ComplianceRadarView
from .fleet_operating_dashboard import FleetOperatingDashboardView
from .fuel_water_dashboard import FuelWaterDashboardView
from .rig_operations_dashboard import RigOperationsDashboardView, RigOperationsThingsToCheckView
from .rig_moves_dashboard import RigMovesDashboardView
from .safety_performance_dashboard import SafetyPerformanceDashboardView
from .contract_exposure_dashboard import ContractExposureDashboardView
from .rig_health_dashboard import RigHealthDashboardView
from .it_asset_dashboard import ItAssetDashboardView
from .npt_dashboard import NptDashboardView
from .incident_dashboard import (
    IncidentDashboardDrilldownPrintView,
    IncidentDashboardDrilldownView,
    IncidentDashboardExportView,
    IncidentDashboardMetaView,
    IncidentDashboardView,
)
from .user_shortcuts import UserShortcutsView
from .token_security import SerosTokenRefreshView
from .media_views import MediaFileView
from .operations_analytics import OperationsAnalyticsExportView, OperationsAnalyticsView
from .drilling_tripping_analysis import DrillingTrippingAnalysisExportView, DrillingTrippingAnalysisView
from .drilling_daily_data import DrillingDailyDataExportView, DrillingDailyDataView
from .activity_monitor import (
    ActivityClosureAnalysisExportView,
    ActivityClosureAnalysisView,
    ActivityClosureDrilldownView,
    ActivityMonitorDetailView,
    ActivityMonitorExportView,
    ActivityMonitorSuggestView,
    ActivityMonitorView,
)
from .mis_hse_return import (
    MisHseReturnActivitiesView,
    MisHseReturnDetailView,
    MisHseReturnEnvironmentView,
    MisHseReturnIncidentsView,
    MisHseReturnManhoursView,
    MisHseReturnMeetingsView,
    MisHseReturnView,
)
from .mis_hse_review import MisHseReviewMetaView, MisHseReviewPrintView, MisHseReviewView, ProjectRigsView

router = DefaultRouter()
router.register("admin/notices", NoticeViewSet, basename="admin-notice")
router.register("admin/banner-events", BannerEventViewSet, basename="admin-banner-event")
router.register("admin/birthday-people", birthday_views.BirthdayPersonViewSet, basename="admin-birthday-person")
router.register("reports/incidents", reports_views.IncidentViewSet, basename="report-incident")
router.register("qhse/incidents", IncidentDetailViewSet, basename="qhse-incident")
router.register("qhse/incident-root-causes", IncidentRootCauseViewSet, basename="qhse-incident-root-cause")
router.register("qhse/incident-actions", IncidentActionViewSet, basename="qhse-incident-action")
router.register("qhse/incident-register", IncidentRegisterViewSet, basename="qhse-incident-register")
router.register("qhse/hazard-id-card", HazardIdCardViewSet, basename="qhse-hazard-id-card")
router.register("qhse/hse-drill-record", HseDrillRecordHdrViewSet, basename="qhse-hse-drill-record")
router.register("qhse/leading-indicators", LeadingIndicatorsViewSet, basename="qhse-leading-indicators")
router.register("qhse/lagging-indicators", LaggingIndicatorsViewSet, basename="qhse-lagging-indicators")
router.register("qhse/training-log", TrainingLogHdrViewSet, basename="qhse-training-log")
router.register("qhse/training-log-trainees", TrainingLogDtlViewSet, basename="qhse-training-log-trainees")
router.register("qhse/cert-to-rank-mapping", CertToRankMappingViewSet, basename="qhse-cert-to-rank-mapping")
router.register("qhse/training-org", TrainingOrgHdrViewSet, basename="qhse-training-org")
router.register("qhse/training-org-trainers", TrainingOrgDtlViewSet, basename="qhse-training-org-trainers")
router.register("qhse/training-group", TrainingGroupHdrViewSet, basename="qhse-training-group")
router.register("qhse/training-group-ranks", TrainingGroupDtlViewSet, basename="qhse-training-group-ranks")
router.register("qhse/corrective-actions", CorrectiveActionViewSet, basename="qhse-corrective-actions")
router.register("qhse/hse-weekly-drill", HseWeeklyDrillHdrViewSet, basename="qhse-hse-weekly-drill")
router.register("qhse/hse-weekly-drill-details", HseWeeklyDrillDtlViewSet, basename="qhse-hse-weekly-drill-details")
router.register("qhse/hse-drill-record-events", HseDrillRecordEventViewSet, basename="qhse-hse-drill-record-events")
router.register(
    "qhse/hse-drill-record-observations", HseDrillRecordObservationViewSet, basename="qhse-hse-drill-record-observations"
)
router.register(
    "qhse/hse-drill-record-improvements", HseDrillRecordImprovementViewSet, basename="qhse-hse-drill-record-improvements"
)
router.register(
    "qhse/hse-drill-record-corrective-actions",
    HseDrillRecordCorrectiveActionViewSet,
    basename="qhse-hse-drill-record-corrective-actions",
)
router.register("reports/hazard-cards", reports_views.HazardCardViewSet, basename="report-hazard-card")
router.register("reports/it-assets", reports_views.ItAssetReportViewSet, basename="report-it-asset")
router.register("masters/cost-centre-types", masters_views.MstCostCentreTypeViewSet, basename="mst-cost-centre-type")
router.register("masters/contractors", masters_views.MstContractorViewSet, basename="mst-contractor")
router.register("masters/cert-institutes", masters_views.MstCertInstituteViewSet, basename="mst-cert-institute")
router.register(
    "masters/email-notification-types",
    masters_views.MstEmailNotificationTypeViewSet,
    basename="mst-email-notification-type",
)
router.register("masters/operators", masters_views.MstOperatorViewSet, basename="mst-operator")
router.register("masters/rig-types", masters_views.MstRigTypeViewSet, basename="mst-rig-type")
router.register("masters/rig-subtypes", masters_views.MstRigSubtypeViewSet, basename="mst-rig-subtype")
router.register("masters/rigs", masters_views.MstRigViewSet, basename="mst-rig")
router.register("masters/cost-centres", masters_views.MstCostCentreViewSet, basename="mst-cost-centre")
router.register("masters/competency", masters_views.MstCompetencyViewSet, basename="mst-competency")
router.register("masters/eds", masters_views.MstEdViewSet, basename="mst-ed")
router.register("masters/areas-of-interest", masters_views.MstAreaOfInterestViewSet, basename="mst-area-of-interest")
router.register("masters/mitc", masters_views.MstMitcViewSet, basename="mst-mitc")
router.register("masters/ed-types", masters_views.MstEdTypeViewSet, basename="mst-ed-type")
router.register("masters/departments", masters_views.MstDepartmentViewSet, basename="mst-department")
router.register("masters/fs-categories", masters_views.MstFsCategoryViewSet, basename="mst-fs-category")
router.register("masters/ranks", masters_views.MstRankViewSet, basename="mst-rank")
router.register(
    "masters/job-description-headers",
    masters_views.JobDescriptionHdrViewSet,
    basename="jd-header",
)
router.register(
    "masters/job-description-details",
    masters_views.JobDescriptionDtlViewSet,
    basename="jd-detail",
)
router.register(
    "masters/travel-eligibility",
    masters_views.TravelEligibilityViewSet,
    basename="travel-eligibility",
)
router.register(
    "masters/reporting-structure",
    masters_views.ReportingStructureViewSet,
    basename="reporting-structure",
)
router.register("masters/rig-operations", masters_views.MstRigOperationViewSet, basename="rig-operation")
router.register(
    "masters/contact-exposure-types",
    masters_views.MstContactExposureTypeViewSet,
    basename="contact-exposure-type",
)
router.register("masters/indicator-types", masters_views.MstIndicatorTypeViewSet, basename="indicator-type")
router.register(
    "masters/indicator-subtypes",
    masters_views.MstIndicatorSubtypeViewSet,
    basename="indicator-subtype",
)
router.register("masters/parts-of-body", masters_views.MstPartsOfBodyViewSet, basename="parts-of-body")
router.register("masters/qhse-categories", masters_views.MstQhseCategoryViewSet, basename="qhse-category")
router.register("masters/hse-activities", masters_views.MstHseActivityViewSet, basename="hse-activity")
router.register("masters/hse-consumables", masters_views.MstHseConsumableViewSet, basename="hse-consumable")
router.register(
    "masters/hse-manhours-parties", masters_views.MstHseManhoursPartyViewSet, basename="hse-manhours-party"
)
router.register("masters/hse-meetings", masters_views.MstHseMeetingViewSet, basename="hse-meeting")
router.register("masters/hse-drills", masters_views.MstHseDrillViewSet, basename="hse-drill")
router.register("masters/hazard-types", masters_views.MstHazardTypeViewSet, basename="hazard-type")
router.register("masters/users", masters_views.MstUserViewSet, basename="mst-user")
router.register(
    "masters/user-rig-mapping",
    masters_views.MstUserRigMappingViewSet,
    basename="user-rig-mapping",
)
router.register(
    "masters/user-category-mapping",
    masters_views.MstUserFsCatgMappingViewSet,
    basename="user-category-mapping",
)
router.register(
    "masters/doc-to-sign-mapping",
    masters_views.DocToSignMappingViewSet,
    basename="doc-to-sign-mapping",
)
router.register(
    "masters/interviewer-mapping",
    masters_views.MstInterviewerViewSet,
    basename="interviewer-mapping",
)
router.register(
    "masters/fs-catg-to-rig-type-mapping",
    masters_views.FsCatgToRigTypeMappingViewSet,
    basename="fs-catg-to-rig-type-mapping",
)
router.register("masters/fs-employees", masters_views.MstFsEmployeeViewSet, basename="mst-fs-employee")
router.register("masters/fs-emp-cur-status", masters_views.FsEmpCurStatusViewSet, basename="fs-emp-cur-status")
router.register(
    "masters/fs-catg-to-rank-mapping",
    masters_views.FsCatgToRankMappingViewSet,
    basename="fs-catg-to-rank-mapping",
)
router.register(
    "masters/rank-classification",
    masters_views.RankClassificationViewSet,
    basename="rank-classification",
)
router.register("masters/emp-natures", masters_views.MstEmpNatureViewSet, basename="mst-emp-nature")
router.register("masters/emp-types", masters_views.MstEmpTypeViewSet, basename="mst-emp-type")
router.register(
    "masters/nationality-to-emp-type-mapping",
    masters_views.NationalityToEmpTypeMappingViewSet,
    basename="nationality-to-emp-type-mapping",
)
router.register(
    "masters/crew-change-reliever-mapping",
    masters_views.CrewChangeRelieverMappingViewSet,
    basename="crew-change-reliever-mapping",
)
router.register("masters/workgroups", masters_views.MstWorkgroupViewSet, basename="mst-workgroup")
router.register(
    "masters/wkgrp-indicator-type-mapping",
    masters_views.WkgrpIndicatorTypeMappingViewSet,
    basename="wkgrp-indicator-type-mapping",
)
router.register(
    "masters/organisational-grps", masters_views.MstOrganisationalGrpViewSet, basename="mst-organisational-grp"
)
router.register("masters/business-grps", masters_views.MstBusinessGrpViewSet, basename="mst-business-grp")
router.register("masters/companies", masters_views.MstCompanyViewSet, basename="mst-company")
router.register(
    "masters/cost-centre-to-company-mapping",
    masters_views.CostCentreToCompanyMappingViewSet,
    basename="cost-centre-to-company-mapping",
)
router.register(
    "masters/company-to-location-mapping",
    masters_views.CompanyToLocationMappingViewSet,
    basename="company-to-location-mapping",
)
router.register(
    "masters/rig-site-mapping", masters_views.RigSiteMappingViewSet, basename="rig-site-mapping"
)
router.register("masters/crew-groups", masters_views.MstCrewGrpViewSet, basename="crew-group")
router.register(
    "masters/rig-crew-exceptions", masters_views.RigCrewExceptionViewSet, basename="rig-crew-exception"
)
router.register(
    "masters/crew-schedule-exceptions",
    masters_views.CrewScheduleExceptionViewSet,
    basename="crew-schedule-exception",
)
router.register("masters/continents", masters_views.MstContinentViewSet, basename="mst-continent")
router.register("masters/countries", masters_views.MstCountryViewSet, basename="mst-country")
router.register("masters/country-states", masters_views.MstCountryStateViewSet, basename="mst-country-state")
router.register("masters/vessel-depts", masters_views.MstVesselDeptViewSet, basename="mst-vessel-dept")
router.register("masters/locations", masters_views.MstLocationViewSet, basename="location")
router.register("masters/currencies", masters_views.MstCurrencyViewSet, basename="currency")
router.register("masters/drilling-rate-types", masters_views.MstDrillingRateViewSet, basename="drilling-rate-type")
router.register("masters/project-contracts", masters_views.ProjectContractViewSet, basename="project-contract")
router.register(
    "masters/project-contract-lines",
    masters_views.ProjectContractDtlViewSet,
    basename="project-contract-line",
)
router.register(
    "masters/project-drilling-rates",
    masters_views.ProjectDrillingRateViewSet,
    basename="project-drilling-rate",
)
router.register(
    "masters/drilling-operations",
    masters_views.MstDrillingOperationViewSet,
    basename="drilling-operation",
)
router.register(
    "masters/drilling-sections",
    masters_views.MstDrillingSectionViewSet,
    basename="drilling-section",
)
router.register(
    "masters/drilling-work-shifts",
    masters_views.MstDrillingWorkShiftViewSet,
    basename="drilling-work-shift",
)
router.register("masters/it-asset-types", masters_views.MstItAssetTypeViewSet, basename="mst-it-asset-type")
router.register(
    "masters/it-asset-subtypes", masters_views.MstItAssetSubtypeViewSet, basename="mst-it-asset-subtype"
)
router.register("masters/it-asset-mfgs", masters_views.MstItAssetMfgViewSet, basename="mst-it-asset-mfg")
router.register(
    "masters/it-asset-models", masters_views.MstItAssetModelViewSet, basename="mst-it-asset-model"
)
router.register("masters/vendors", masters_views.MstxVendorViewSet, basename="mstx-vendor")
router.register("masters/signable-docs", masters_views.MstSignableDocViewSet, basename="mst-signable-doc")
router.register("masters/diesel-prices", masters_views.DieselPriceViewSet, basename="diesel-price")
router.register("masters/rig-month-plans", masters_views.RigMonthPlanViewSet, basename="rig-month-plan")
router.register("masters/ilm-rate-terms", masters_views.IlmRateTermViewSet, basename="ilm-rate-term")
router.register("masters/rig-alert-recipients", masters_views.RigToEmailMappingViewSet, basename="rig-alert-recipient")
router.register("masters/vendor-types", masters_views.MstVendorTypeViewSet, basename="mst-vendor-type")
router.register("it-asset/it-assets", masters_views.MstItAssetViewSet, basename="it-asset")
router.register(
    "masters/company-locations", masters_views.MstCompanyLocationViewSet, basename="mst-company-location"
)
router.register(
    "masters/company-loc-types", masters_views.MstCompanyLocTypeViewSet, basename="mst-company-loc-type"
)
router.register(
    "masters/company-loc-ownerships",
    masters_views.MstCompanyLocOwnershipViewSet,
    basename="mst-company-loc-ownership",
)
router.register(
    "it-asset/it-asset-holders", masters_views.ItAssetHolderViewSet, basename="it-asset-holder"
)
router.register("masters/it-accessories", masters_views.MstItAccessoryViewSet, basename="mst-it-accessory")
router.register(
    "masters/financial-years", masters_views.MstFinancialYearViewSet, basename="mst-financial-year"
)
router.register(
    "masters/buss-cert-issue-authorities",
    masters_views.MstBussCertIssueAuthorityViewSet,
    basename="mst-buss-cert-issue-authority",
)
router.register(
    "masters/buss-cert-types", masters_views.MstBussCertTypeViewSet, basename="mst-buss-cert-type"
)
router.register("masters/buss-certs", masters_views.MstBussCertViewSet, basename="mst-buss-cert")
router.register("qhse/rig-certificates", masters_views.RigCertViewSet, basename="rig-cert")
router.register(
    "qhse/rig-certificate-schedule", masters_views.RigCertScheduleViewSet, basename="rig-cert-schedule"
)
router.register("qhse/activities", masters_views.MstActivityViewSet, basename="mst-activity")
router.register("masters/cert-types", masters_views.MstCertTypeViewSet, basename="mst-cert-type")
router.register("masters/certs", masters_views.MstCertViewSet, basename="mst-cert")
router.register("masters/qualifications", masters_views.MstQualificationViewSet, basename="mst-qualification")
router.register("masters/serv-types", masters_views.MstServTypeViewSet, basename="mst-serv-type")
router.register("masters/serv-subtypes", masters_views.MstServSubtypeViewSet, basename="mst-serv-subtype")
router.register(
    "masters/fs-catg-to-sstype", masters_views.MstFsCatgToSstypeViewSet, basename="mst-fs-catg-to-sstype"
)
router.register("masters/incident-types", masters_views.MstIncidentTypeViewSet, basename="mst-incident-type")
router.register("masters/incident-causes", masters_views.MstIncidentCauseViewSet, basename="mst-incident-cause")
router.register(
    "masters/incident-subcauses", masters_views.MstIncidentSubcauseViewSet, basename="mst-incident-subcause"
)
router.register("masters/work-locations", masters_views.MstWorkLocationViewSet, basename="mst-work-location")
router.register("masters/relations", masters_views.MstRelationDtlViewSet, basename="mst-relation")
router.register("masters/leaving-reasons", masters_views.MstLeavingReasonViewSet, basename="mst-leaving-reason")
router.register(
    "masters/leaving-reason-details", masters_views.MstLeavingReasonDtlViewSet, basename="mst-leaving-reason-dtl"
)
router.register("masters/business-systems", masters_views.MstBusinessSystemViewSet, basename="mst-business-system")
router.register("masters/mail-alerts", masters_views.MailAlertDtlViewSet, basename="mail-alert-dtl")
router.register(
    "masters/mail-alert-to-users", masters_views.MailAlertToUserViewSet, basename="mail-alert-to-user"
)
router.register(
    "masters/mail-recipient-mappings", masters_views.MailRecipientMappingViewSet, basename="mail-recipient-mapping"
)
router.register(
    "masters/notification-triggers", masters_views.NotificationTriggerViewSet, basename="notification-trigger"
)
router.register("masters/alert-senders", masters_views.AlertSenderViewSet, basename="alert-sender")
router.register(
    "it-asset/it-accessory-holders", masters_views.ItAccessoryHolderViewSet, basename="it-accessory-holder"
)
router.register("drilling/drilling-information", drilling_views.DrillingHdrViewSet, basename="drilling-hdr")
router.register("masters/approval-codes", masters_views.MstApprovalCodeViewSet, basename="mst-approval-code")
router.register("masters/approver-mappings", approvals_views.ApproverMappingViewSet, basename="approver-mapping")
router.register("drilling/drilling-report", drilling_dtl_views.DrillingDtlViewSet, basename="drilling-dtl")

urlpatterns = [
    path("qhse/training-report/categories/", TrainingReportCategoriesView.as_view(), name="qhse-training-report-categories"),
    path("qhse/training-report/preview/", TrainingReportPreviewView.as_view(), name="qhse-training-report-preview"),
    path("qhse/training-report/export/", TrainingReportExportView.as_view(), name="qhse-training-report-export"),
    path("qhse/hse-drill-report/export/", HseDrillReportExportView.as_view(), name="qhse-hse-drill-report-export"),
    path("", include(router.urls)),
    path("health/", views.health, name="health"),
    path("drilling/rig-options/", drilling_views.rig_options_api, name="drilling_rig_options"),
    path("drilling/resolve-well/", drilling_dtl_views.resolve_well_api, name="drilling_resolve_well"),
    path("drilling/my-rigs/", drilling_dtl_views.my_rigs_api, name="drilling_my_rigs"),
    path("drilling/performance-dashboard/", PerformanceDashboardView.as_view(), name="drilling_performance_dashboard"),
    path(
        "drilling/performance-dashboard/export/",
        PerformanceDashboardExportView.as_view(),
        name="drilling_performance_dashboard_export",
    ),
    path(
        "dashboards/rig-utilisation/",
        RigUtilisationDashboardView.as_view(),
        name="dashboards_rig_utilisation",
    ),
    path(
        "dashboards/drilling-performance/",
        DrillingPerformanceDashboardView.as_view(),
        name="dashboards_drilling_performance",
    ),
    path("dashboards/compliance-radar/", ComplianceRadarView.as_view(), name="dashboards_compliance_radar"),
    path("dashboards/compliance-radar/export/", ComplianceRadarExportView.as_view(), name="dashboards_compliance_radar_export"),
    path("dashboard/digest/", ComplianceDigestView.as_view(), name="dashboard_digest"),
    path("dashboards/safety-performance/", SafetyPerformanceDashboardView.as_view(), name="dashboards_safety_performance"),
    path("dashboards/fuel-water/", FuelWaterDashboardView.as_view(), name="dashboards_fuel_water"),
    path("dashboards/rig-operations/", RigOperationsDashboardView.as_view(), name="dashboards_rig_operations"),
    path("dashboards/rig-operations/things-to-check/", RigOperationsThingsToCheckView.as_view(), name="dashboards_rig_operations_things_to_check"),
    path("dashboards/rig-moves/", RigMovesDashboardView.as_view(), name="dashboards_rig_moves"),
    path(
        "dashboards/fleet-operating-picture/",
        FleetOperatingDashboardView.as_view(),
        name="dashboards_fleet_operating_picture",
    ),
    path(
        "dashboards/contract-exposure/",
        ContractExposureDashboardView.as_view(),
        name="dashboards_contract_exposure",
    ),
    path(
        "dashboards/rig-health/",
        RigHealthDashboardView.as_view(),
        name="dashboards_rig_health",
    ),
    path(
        "dashboards/it-asset-overview/",
        ItAssetDashboardView.as_view(),
        name="dashboards_it_asset_overview",
    ),
    path(
        "dashboards/npt-analysis/",
        NptDashboardView.as_view(),
        name="dashboards_npt_analysis",
    ),
    path(
        "dashboards/incident-dashboard/",
        IncidentDashboardView.as_view(),
        name="dashboards_incident_dashboard",
    ),
    path(
        "dashboards/incident-dashboard/meta/",
        IncidentDashboardMetaView.as_view(),
        name="dashboards_incident_dashboard_meta",
    ),
    path(
        "dashboards/incident-dashboard/export/",
        IncidentDashboardExportView.as_view(),
        name="dashboards_incident_dashboard_export",
    ),
    path(
        "dashboards/incident-dashboard/drilldown/",
        IncidentDashboardDrilldownView.as_view(),
        name="dashboards_incident_dashboard_drilldown",
    ),
    path(
        "dashboards/incident-dashboard/drilldown/print/",
        IncidentDashboardDrilldownPrintView.as_view(),
        name="dashboards_incident_dashboard_drilldown_print",
    ),
    path("drilling/operations-analytics/", OperationsAnalyticsView.as_view(), name="drilling_operations_analytics"),
    path(
        "drilling/operations-analytics/export/",
        OperationsAnalyticsExportView.as_view(),
        name="drilling_operations_analytics_export",
    ),
    path(
        "drilling/drilling-tripping-analysis/",
        DrillingTrippingAnalysisView.as_view(),
        name="drilling_tripping_analysis",
    ),
    path(
        "drilling/drilling-tripping-analysis/export/",
        DrillingTrippingAnalysisExportView.as_view(),
        name="drilling_tripping_analysis_export",
    ),
    path("drilling/drilling-daily-data/", DrillingDailyDataView.as_view(), name="drilling_daily_data"),
    path(
        "drilling/drilling-daily-data/export/",
        DrillingDailyDataExportView.as_view(),
        name="drilling_daily_data_export",
    ),
    path("qhse/activity-monitor/", ActivityMonitorView.as_view(), name="qhse_activity_monitor"),
    path("qhse/activity-monitor/suggest/", ActivityMonitorSuggestView.as_view(), name="qhse_activity_monitor_suggest"),
    path("qhse/activity-monitor/export/", ActivityMonitorExportView.as_view(), name="qhse_activity_monitor_export"),
    path("qhse/activity-monitor/<int:pk>/", ActivityMonitorDetailView.as_view(), name="qhse_activity_monitor_detail"),
    path("qhse/mis-hse-return/", MisHseReturnView.as_view(), name="qhse_mis_hse_return"),
    path("qhse/mis-hse-return/<int:pk>/", MisHseReturnDetailView.as_view(), name="qhse_mis_hse_return_detail"),
    path(
        "qhse/mis-hse-return/<int:pk>/manhours/",
        MisHseReturnManhoursView.as_view(),
        name="qhse_mis_hse_return_manhours",
    ),
    path(
        "qhse/mis-hse-return/<int:pk>/incidents/",
        MisHseReturnIncidentsView.as_view(),
        name="qhse_mis_hse_return_incidents",
    ),
    path(
        "qhse/mis-hse-return/<int:pk>/meetings/",
        MisHseReturnMeetingsView.as_view(),
        name="qhse_mis_hse_return_meetings",
    ),
    path(
        "qhse/mis-hse-return/<int:pk>/activities/",
        MisHseReturnActivitiesView.as_view(),
        name="qhse_mis_hse_return_activities",
    ),
    path(
        "qhse/mis-hse-return/<int:pk>/environment/",
        MisHseReturnEnvironmentView.as_view(),
        name="qhse_mis_hse_return_environment",
    ),
    path("qhse/mis-hse-review/meta/", MisHseReviewMetaView.as_view(), name="qhse_mis_hse_review_meta"),
    path("qhse/mis-hse-review/project-rigs/", ProjectRigsView.as_view(), name="qhse_mis_hse_review_project_rigs"),
    path("qhse/mis-hse-review/", MisHseReviewView.as_view(), name="qhse_mis_hse_review"),
    path("qhse/mis-hse-review/print/", MisHseReviewPrintView.as_view(), name="qhse_mis_hse_review_print"),
    path(
        "qhse/activity-closure-analysis/",
        ActivityClosureAnalysisView.as_view(),
        name="qhse_activity_closure_analysis",
    ),
    path(
        "qhse/activity-closure-analysis/drilldown/",
        ActivityClosureDrilldownView.as_view(),
        name="qhse_activity_closure_analysis_drilldown",
    ),
    path(
        "qhse/activity-closure-analysis/export/",
        ActivityClosureAnalysisExportView.as_view(),
        name="qhse_activity_closure_analysis_export",
    ),
    path("media/<path:path>", MediaFileView.as_view(), name="media_file"),
    path("auth/login-key/", views.login_key_api, name="login_key"),
    path("auth/token/", views.AuditedTokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/token/refresh/", SerosTokenRefreshView.as_view(), name="token_refresh"),
    path("auth/me/", views.me, name="me"),
    path("auth/logout/", views.logout_api, name="logout"),
    path("dashboard/", views.dashboard_api, name="dashboard"),
    path("user-shortcuts/", UserShortcutsView.as_view(), name="user_shortcuts"),
    # User Rights
    path("admin/users/", views.admin_users_api, name="admin_users"),
    path("admin/users/<int:user_id>/perms/", views.admin_user_perms_api, name="admin_user_perms"),
    path("admin/users/<int:user_id>/perms/save/",views.admin_user_perms_save_api,name="admin_user_perms_save"),
    path("admin/users/<int:user_id>/toggle-admin/",views.admin_user_admin_toggle_api,name="admin_user_admin_toggle"),
    # Permission presets
    path("admin/permission-presets/", views.admin_permission_presets_api, name="admin_permission_presets"),
    path(
        "admin/permission-presets/create/",
        views.admin_permission_preset_create_api,
        name="admin_permission_preset_create",
    ),
    path(
        "admin/permission-presets/<int:preset_id>/delete/",
        views.admin_permission_preset_delete_api,
        name="admin_permission_preset_delete",
    ),
    # Audit Trail
    path("admin/audit/facets/", views.admin_audit_facets_api, name="admin_audit_facets"),
    path("admin/audit/", views.admin_audit_list_api, name="admin_audit_list"),
    path("admin/audit/history/", views.admin_audit_history_api, name="admin_audit_history"),
    path("admin/history-settings/", views.admin_history_settings_api, name="admin_history_settings"),
    path("admin/audit/<int:entry_id>/revert/preview/", views.admin_audit_revert_preview_api, name="admin_audit_revert_preview"),
    path("admin/audit/<int:entry_id>/revert/", views.admin_audit_revert_api, name="admin_audit_revert"),
    path("notices/live/", live_notices_api, name="notices_live"),
    path("birthday-greeting/claim/", claim_birthday_greeting, name="birthday_greeting_claim"),
    path("banner/active/", active_banner_api, name="banner_active"),
    path("sero/outfits/", sero_look.outfits_api, name="sero_outfits"),
    path("sero/outfits/<int:outfit_id>/", sero_look.outfit_detail_api, name="sero_outfit_detail"),
    path("sero/settings/", sero_look.settings_api, name="sero_settings"),
    path("admin/birthday-templates/", birthday_views.templates_api, name="birthday_templates"),
    path("admin/birthday-templates/preview/", birthday_views.template_preview_api, name="birthday_template_preview"),
    path("admin/birthday-templates/<int:template_id>/", birthday_views.template_detail_api, name="birthday_template_detail"),
    path("admin/birthday-mailer/overview/", birthday_views.overview_api, name="birthday_overview"),
    path("admin/birthday-mailer/test-send/", birthday_views.test_send_api, name="birthday_test_send"),
    path("admin/holiday-events/", holiday_views.events_api, name="holiday_events"),
    path("admin/holiday-events/check-pictures/", holiday_views.check_pictures_api, name="holiday_check_pictures"),
    path("admin/holiday-events/<int:event_id>/", holiday_views.event_detail_api, name="holiday_event_detail"),
    path("admin/holiday-mailer/overview/", holiday_views.overview_api, name="holiday_overview"),
    path("admin/holiday-mailer/test-send/", holiday_views.test_send_api, name="holiday_test_send"),
    path("admin/scheduled-mails/", scheduled_mails_views.scheduled_mails_api, name="scheduled_mails"),
    path("admin/scheduled-mails/run-now/", scheduled_mails_views.run_now_api, name="scheduled_mails_run_now"),
    path("admin/scheduler-status/", scheduled_mails_views.scheduler_status_api, name="scheduler_status"),
    path("admin/scheduler-health/smtp-check/", scheduled_mails_views.smtp_check_api, name="scheduler_smtp_check"),
    path("admin/scheduled-mails/jobs/<str:job_key>/<str:state>/", scheduled_mails_views.job_switch_api, name="scheduled_mails_job_switch"),
    path("admin/scheduled-mails/<int:item_id>/email/", scheduled_mails_views.item_email_api, name="scheduled_mail_email"),
    path("admin/scheduled-mails/<int:item_id>/mails/", scheduled_mails_views.item_mails_api, name="scheduled_mail_mails"),
    path("admin/scheduled-mails/<int:item_id>/recipients/", scheduled_mails_views.item_recipients_api, name="scheduled_mail_recipients"),
    path("reports/rig-performance/", rig_performance_views.report_api, name="rig_performance_report"),
    path("reports/rig-performance/download/", rig_performance_views.report_download_api, name="rig_performance_download"),
    path("reports/rig-performance/rate-sheet/", rig_performance_views.rate_sheet_api, name="rig_performance_rate_sheet"),
    path("reports/rig-performance/plan/", rig_performance_views.plan_api, name="rig_performance_plan"),
    path("reports/rig-performance/ilm-terms/", rig_performance_views.ilm_terms_api, name="rig_performance_ilm_terms"),
    path("reports/rig-performance/plan/reopen/", rig_performance_views.reopen_api, name="rig_performance_reopen"),
    path("reports/rig-performance/plan/close/", rig_performance_views.close_api, name="rig_performance_close"),
    path("admin/report-mails/", report_mail_views.reports_api, name="report_mails"),
    path("admin/report-mails/<str:key>/download/", report_mail_views.download_api, name="report_mail_download"),
    path("admin/report-mails/<str:key>/test-send/", report_mail_views.test_send_api, name="report_mail_test_send"),
    path("admin/report-mails/<str:key>/run-now/", report_mail_views.run_now_api, name="report_mail_run_now"),
    path("admin/report-mails/<str:key>/schedule/", report_mail_views.schedule_api, name="report_mail_schedule"),
    path("admin/scheduled-mails/<int:item_id>/skip/", scheduled_mails_views.skip_api, name="scheduled_mail_skip"),
    path("admin/scheduled-mails/<int:item_id>/unskip/", scheduled_mails_views.unskip_api, name="scheduled_mail_unskip"),
    path("admin/scheduled-mails/<int:item_id>/send-now/", scheduled_mails_views.send_now_api, name="scheduled_mail_send_now"),
    path("admin/scheduled-mails/<int:item_id>/resend/", scheduled_mails_views.resend_api, name="scheduled_mail_resend"),
    path("admin/banner-assets/", assets_api, name="banner_assets"),
    path("admin/banner-assets/<int:asset_id>/", asset_detail_api, name="banner_asset_detail"),
    path("banner/assets/<int:asset_id>/file/", asset_file_api, name="banner_asset_file"),
    path("admin/mail-redirect/", views.admin_mail_redirect_api, name="admin_mail_redirect"),
    path("admin/downtime/", downtime_views.downtime_list, name="admin_downtime"),
    path("admin/downtime/<int:pk>/", downtime_views.downtime_one, name="admin_downtime_one"),
    path("admin/downtime/<int:pk>/<str:action>/", downtime_views.downtime_action, name="admin_downtime_action"),
    path("downtime/status/", downtime_views.downtime_status, name="downtime_status"),
    path("admin/mail-summary/", mail_summary_views.admin_mail_summary_api, name="admin_mail_summary"),
    path("admin/mail-summary/test/", mail_summary_views.admin_mail_summary_test_api, name="admin_mail_summary_test"),
    path("admin/email-log/facets/", views.admin_email_log_facets_api, name="admin_email_log_facets"),
    path("admin/email-log/", views.admin_email_log_list_api, name="admin_email_log_list"),
    path("admin/email-log/<int:pk>/body/", views.admin_email_log_body_api, name="admin_email_log_body"),
    # User Management
    path("admin/user-management/",views.admin_user_management_list_api,name="admin_user_management_list"),
    path("admin/user-management/<int:user_id>/",views.admin_user_management_get_api,name="admin_user_management_get"),
    path("admin/user-management/<int:user_id>/update/",views.admin_user_management_update_api,name="admin_user_management_update"),
    path("admin/login-security/",views.admin_login_security_api,name="admin_login_security"),
    path("admin/login-security/unlock/",views.admin_login_security_unlock_api,name="admin_login_security_unlock"),
    path("admin/user-management/<int:user_id>/photo/",views.admin_user_management_photo_api,name="admin_user_management_photo"),
    path("admin/user-management/designations/",views.admin_user_management_designations_api,name="admin_user_management_designations"),
    path("admin/user-management/create/",views.admin_user_management_create_api,name="admin_user_management_create"),
    path("admin/user-management/<int:user_id>/set-password/",views.admin_user_management_set_password_api,name="admin_user_management_set_password"),
    path("admin/user-management/<int:user_id>/remove-password/",views.admin_user_management_remove_password_api,name="admin_user_management_remove_password"),
    path("admin/user-management/<int:user_id>/toggle-active/",views.admin_user_management_toggle_active_api,name="admin_user_management_toggle_active"),
]
