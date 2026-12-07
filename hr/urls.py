"""HR routes, served under /api/hr/. Register every HR viewset on this router; the structure check
(scripts/check_project_structure.py) requests each route without signing in and fails if one answers anything but 401/403."""

from django.urls import path
from rest_framework.routers import DefaultRouter

from hr.views import applicants, candidates, certificates, employee_dashboard, employee_records, employees, evaluations, invites, offer_letter_print, offer_letters, prv_rig_exp, qualifications, relations, visas

router = DefaultRouter()
router.register("candidate-interviews", candidates.CandidateInterviewViewSet, basename="hr-candidate-interview")
router.register("candidate-invites", invites.CandidateInviteViewSet, basename="hr-candidate-invite")
router.register("candidate-evaluations", evaluations.CandidateEvaluationViewSet, basename="hr-candidate-evaluation")
router.register("fs-applicants", applicants.FsApplicantViewSet, basename="hr-fs-applicant")
router.register("fs-offer-letters", offer_letters.OfferLetterViewSet, basename="hr-fs-offer-letter")
router.register("fs-employees", employees.EmployeeViewSet, basename="hr-fs-employees")
router.register("fs-employee-records", employee_records.EmployeeRecordViewSet, basename="hr-fs-employee-record")
router.register("fs-employee-status", employee_records.EmployeeStatusViewSet, basename="hr-fs-employee-status")
router.register("fs-certificates", certificates.FsCertificatesViewSet, basename="hr-fs-certificate")
router.register("fs-prv-rig-exp", prv_rig_exp.FsPrvRigExViewSet, basename="hr-fs-prv-rig-exp")
router.register("fs-qualifications", qualifications.FsQualificationViewSet, basename="hr-fs-qualification")
router.register("fs-visas", visas.FsVisaViewSet, basename="hr-fs-visa")
router.register("fs-relations", relations.FsRelationDtlViewSet, basename="hr-fs-relation")
router.register("fs-offer-letter-print", offer_letter_print.OfferLetterPrintViewSet, basename="hr-fs-offer-letter-print")
router.register("candidate-trainings", candidates.CandidateTrainingViewSet, basename="hr-candidate-training")
router.register("candidate-experiences", candidates.CandidateExperienceViewSet, basename="hr-candidate-experience")
router.register("candidate-competencies", candidates.CandidateCompetencyViewSet, basename="hr-candidate-competency")

urlpatterns = [
    path("employee-dashboard/options/", employee_dashboard.EmployeeDashboardOptionsView.as_view()),
    path("employee-dashboard/overview/", employee_dashboard.EmployeeDashboardOverviewView.as_view()),
    path("employee-dashboard/report/", employee_dashboard.EmployeeDashboardReportView.as_view()),
    path("employee-dashboard/people/", employee_dashboard.EmployeeDashboardPeopleView.as_view()),
    path("employee-dashboard/export/", employee_dashboard.EmployeeDashboardExportView.as_view()),
] + router.urls
