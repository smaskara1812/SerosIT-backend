"""Moving an employee's joining date (legacy trigger Trg_MFSEMP_UPD_DOJ on Mst_Fs_Employee).

When the joining date of an employee is changed, every record that was dated from the OLD joining date moves to the new one, so the history stays
consistent: the first service line, the current status, basic pay, earnings/deductions, crew group, cost centre and the date on the offer letter.
Call `on_doj_changed` in the same transaction as the edit of the joining date.
"""

from datetime import timedelta

from django.utils import timezone

from core.models import FsEmpCurStatus
from .models import (
    CrewGrpDtl, CrewGrpRotation, FsBasicDtl, FsEmpToCcMapping, FsNewApplDtl, FsOfferLetter, MstFsEmpEdValue, ServiceDetails,
)

ON_SERV_TYPE = 3   # onboard: the line ends at the crew group's off date
OFF_SERV_TYPE = 4  # offboard: the line ends at the crew group's on date


def next_crew_change(emp_id, serv_type_id, line_open=True):
    """The approximate end of the employee's open service line: the first crew-rotation date after its start date, for the employee's open crew group
    (legacy Prc_Crew_Schedule_Rotation, 'Select_Crew_Grp_Schedule'). Onboard lines (type 3) end on the off date, offboard lines (type 4) on the on date.
    The procedure reads the start date from the employee's OPEN service line (no 'to' date) and the group with no 'to' date; if either is missing,
    or the service type is neither 3 nor 4, there is no date (None)."""
    line = ServiceDetails.objects.filter(fs_emp_id=emp_id, serv_subtype_to__isnull=True).first() if line_open else None
    group = CrewGrpDtl.objects.filter(fs_emp_id=emp_id, crew_grp_to__isnull=True).first()
    column = {ON_SERV_TYPE: "crew_grp_off_dt", OFF_SERV_TYPE: "crew_grp_on_dt"}.get(serv_type_id)
    if not (line and group and column):
        return None
    return (
        CrewGrpRotation.objects.filter(crew_grp_id=group.crew_grp_id, **{f"{column}__gt": line.serv_subtype_from})
        .order_by(column).values_list(column, flat=True).first()
    )


def on_doj_changed(emp, old_doj, new_doj, user_id=None):
    """Moves everything dated from `old_doj` to `new_doj`. Returns a dict of how many rows moved per table (for the log)."""
    if not new_doj or not old_doj or new_doj == old_doj:
        return {}
    now = timezone.now()
    moved = {}

    line = ServiceDetails.objects.filter(fs_emp_id=emp.pk, serv_subtype_from=old_doj).first()
    appx = None
    if line:
        # as in the trigger: the line is moved first, then the crew date is read from the (moved) open line
        line.serv_subtype_from, line.appx_end_dt, line.mod_user_id, line.mod_dt = new_doj, None, user_id, now
        line.save(update_fields=["serv_subtype_from", "appx_end_dt", "mod_user_id", "mod_dt"])
        appx = next_crew_change(emp.pk, line.serv_type_id)
        line.appx_end_dt = appx
        line.save(update_fields=["serv_subtype_from", "appx_end_dt", "mod_user_id", "mod_dt"])
        moved["service_details"] = 1

    moved["cur_status"] = FsEmpCurStatus.objects.filter(pk=emp.pk).update(
        serv_subtype_from=new_doj, appx_end_dt=appx, cur_rank_from=new_doj, wage_process_dt=new_doj - timedelta(days=1),
        mod_user_id=user_id, mod_dt=now.date(),
    )

    for basic in FsBasicDtl.objects.filter(fs_emp_id=emp.pk, basic_from=old_doj):
        basic.basic_from = new_doj
        basic.upgrade_dt = max(basic.upgrade_dt, new_doj) if basic.upgrade_dt else new_doj
        basic.mod_user_id, basic.mod_dt = user_id, now
        basic.save(update_fields=["basic_from", "upgrade_dt", "mod_user_id", "mod_dt"])
        moved["basic"] = moved.get("basic", 0) + 1

    moved["ed_values"] = MstFsEmpEdValue.objects.filter(fs_emp_id=emp.pk, fs_emp_ed_value_from=old_doj).update(
        fs_emp_ed_value_from=new_doj, mod_user_id=user_id, mod_dt=now)
    moved["crew_group"] = CrewGrpDtl.objects.filter(fs_emp_id=emp.pk, crew_grp_from=old_doj).update(
        crew_grp_from=new_doj, mod_user_id=user_id, mod_dt=now)
    moved["cost_centre"] = FsEmpToCcMapping.objects.filter(fs_emp_id=emp.pk, mapping_from=old_doj).update(
        mapping_from=new_doj, mod_user_id=user_id, mod_dt=now)

    appl = FsNewApplDtl.objects.filter(fs_emp_id=emp.pk).first()
    if appl:
        moved["offer_letter"] = FsOfferLetter.objects.filter(fs_new_appl_id=appl.pk).update(fs_offer_letter_doj=new_doj)
    return {k: v for k, v in moved.items() if v}
