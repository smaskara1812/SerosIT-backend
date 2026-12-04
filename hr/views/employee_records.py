"""Rig Personnel > FS Employee and FS Employee Status: the employee record and the current status of an employee, as pages of their own under Rig Personnel.

They are the same tables and the same rules as the Masters pages they replaced (core MstFsEmployeeViewSet and FsEmpCurStatusViewSet: serializers, the
joining-date move and the staff-ID rule all come with them); only the door differs. Each page has its own right (hr.fs_employee, hr.fs_emp_status) and a person
sees only the FS categories mapped to them, as on the other joiner pages. An employee is made from an applicant (Make employee) and never deleted from here, so
create and delete are refused on the employee record. A status can be added, edited and deleted, as before.
"""

from rest_framework.response import Response

from core.masters_views import FsEmpCurStatusViewSet, MstFsEmployeeViewSet
from core.permissions import HasMenuPermission
from core.training_group import allowed_category_ids

ENTITY_KEY = "hr.fs_employee"
STATUS_ENTITY_KEY = "hr.fs_emp_status"


class EmployeeRecordViewSet(MstFsEmployeeViewSet):
    entity_key = ENTITY_KEY
    permission_classes = [HasMenuPermission]
    lookup = False  # a dropdown source is the Masters list, not this one
    http_method_names = ["get", "head", "options", "patch", "post", "delete"]  # post/delete are only the photo upload and removal

    def get_queryset(self):
        qs = super().get_queryset()
        allowed = allowed_category_ids(self.request)
        return qs if allowed is None else qs.filter(fs_category_id__in=allowed)

    def create(self, request, *args, **kwargs):
        return Response({"error": "An employee is made from an applicant: use Make employee on the Waiting to join tab."}, status=405)

    def destroy(self, request, *args, **kwargs):
        return Response({"error": "An employee cannot be deleted from here."}, status=405)


class EmployeeStatusViewSet(FsEmpCurStatusViewSet):
    entity_key = STATUS_ENTITY_KEY
    permission_classes = [HasMenuPermission]
    lookup = False

    def get_queryset(self):
        qs = super().get_queryset()
        allowed = allowed_category_ids(self.request)
        return qs if allowed is None else qs.filter(fs_category_id__in=allowed)
