"""Applicant -> employee: the transfer service behind Rig Personnel > Employee (legacy clsFs_New_Appl_Transfer + clsMst_Fs_Employee.InsertMe + the trigger
Trg_MFSEMP_INS_INTO_CS_SD_AFT_INS). One call, one transaction: either the person becomes an employee with every starting row, or nothing is written.

What one transfer writes (legacy table in brackets):
  * the employee (Mst_Fs_Employee), copied from the applicant plus what HR confirms on the Employee page;
  * current status and the first service line, always "On-board / Not yet on rig" (serv type 3, subtype 7) from the joining date (trigger);
  * basic pay (Fs_Basic_Dtl) and one earnings row per other component of the offer letter (Mst_Fs_Emp_ED_Value), plus the Cost to Company row (ED 28);
  * the crew group (Crew_Grp_Dtl), the cost centre (Fs_Emp_To_CC_Mapping), the client manpower approval (Manpower_Approval), the passport/CDC scan paths;
  * an empty bank/statutory record (Fs_Official_Info), or, for a re-hire, a copy of the former employee's record and of seven other tables (see REHIRE_COPIES);
  * the applicant becomes Joined (J) and points at the new employee.

The legacy stored procedure Prc_Mst_Fs_Employee, which does the pay / crew / cost-centre / manpower rows, was not available, so those rules are INFERRED from the
legacy rows of employees joined in 2025-26 (see the notes beside each step). They are the part to confirm with HR.
"""

import calendar
import re
from datetime import date, timedelta

from django.db import transaction
from django.utils import timezone

from core import audit as _audit
from core.models import (
    FsEmpCurStatus, MstCostCentre, MstCrewGrp, MstEmpType, MstFsCategory, MstFsEmployee, MstRank, MstRig,
)

from .certificate_rules import deactivate_expired_older
from .models import (
    CrewGrpDtl, CrewGrpRotation, FsBasicDtl, FsCertificates, FsEmpToCcMapping, FsNewApplDtl, FsOfficialInfo, FsOtherDtl, FsPpCdcScan, FsPrvRigEx, FsQualification, FsRelationDtl,
    FsVisa, ManpowerApproval, MstFsEmpEdValue, MstFsKinDtl, ServiceDetails,
)
from .views.applicants import ntbr_matches

ENTITY = "hr.fs_employees"
ONBOARD_TYPE, ONBOARD_SUBTYPE = 3, 7  # every first service line is "On-board / Not yet on rig" (trigger)
BASIC_ED, CTC_ED = 1, 28  # Basic goes to Fs_Basic_Dtl; the Cost to Company row carries the letter's total
INR, USD = 1, 2  # mst_currency ids
ADULT_YEARS = 17  # joining date must be later than the date of birth plus 17 years (legacy database rule)
# The tables copied from the former employee on a re-hire (legacy trigger, case 1), besides the bank/statutory record that is copied the same way.
REHIRE_COPIES = (FsPrvRigEx, FsQualification, FsVisa, FsRelationDtl, MstFsKinDtl, FsCertificates)


class TransferError(Exception):
    """The transfer cannot go ahead. `problems` is a list of plain sentences for the person at the screen; `ntbr` is set when the only thing in the way is the
    not-to-be-rehired confirmation (the page then asks "do you surely want to proceed?" and sends confirm_ntbr again)."""

    def __init__(self, problems, ntbr=None):
        super().__init__(" ".join(problems))
        self.problems, self.ntbr = list(problems), ntbr or []


# Experience flags HR may set when making the employee (Y/N or left blank); the full record screen edits them later too.
EXPERIENCE_FLAGS = ("vfd_rig_exp", "scr_rig_exp", "hpht_exp", "erd_exp", "nov_exp", "canrig_exp")


def crew_group_options(rig_id, doj=None):
    """The crew groups of a rig for the Crew Group drop-down, as {value, label, hitch, on_off}. As in the legacy list (Fnc_Get_CrewGroup_Dt): with a joining date,
    each group shows the on - off period that contains the date, or the next period that starts after it; no date or no period shows the name alone."""
    if not rig_id:
        return []
    out = []
    for g in MstCrewGrp.objects.filter(rig_id=rig_id).order_by("crew_grp_name"):
        period = None
        if doj:
            rows = CrewGrpRotation.objects.filter(crew_grp_id=g.crew_grp_id)
            period = rows.filter(crew_grp_on_dt__lte=doj, crew_grp_off_dt__gte=doj).order_by("crew_grp_on_dt").first() or rows.filter(crew_grp_on_dt__gt=doj).order_by("crew_grp_on_dt").first()
        on_off = f"{period.crew_grp_on_dt:%d/%m/%Y} - {period.crew_grp_off_dt:%d/%m/%Y}" if period else ""
        out.append({"value": g.crew_grp_id, "label": f"{g.crew_grp_name}  ({on_off})  ·  hitch {g.hitch}" if on_off else f"{g.crew_grp_name}  ·  hitch {g.hitch}", "hitch": g.hitch, "on_off": on_off})
    return out


def _end_of_next_month(today):
    nm_year, nm_month = (today.year + (today.month // 12), today.month % 12 + 1)
    return date(nm_year, nm_month, calendar.monthrange(nm_year, nm_month)[1])


def _plus_years(d, years):
    try:
        return d.replace(year=d.year + years)
    except ValueError:  # 29 February
        return d.replace(year=d.year + years, day=28)


# ── qualifications and previous rig experience entered on the form ──────────────────────────────────────────────────────────────────────────

QUAL_KEYS = ("qualification", "completion_year", "institute_name", "location", "marks_obtained", "remarks")
EXP_KEYS = ("rig_company_name", "rank", "rig", "rig_name", "rig_location", "date_format", "from_dt", "to_dt", "exp_years", "exp_months")


def _int(v):
    return int(v) if str(v if v is not None else "").strip().lstrip("-").isdigit() else None


def _date(v):
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)) if v else None
    except ValueError:
        return None


def prepare_rows(data):
    """The qualification and previous-experience rows sent with the form, checked with the same rules as the two pages. Returns (qualification_rows, experience_rows,
    problems); a row list that was not sent at all comes back as None (nothing entered here: a re-hire then still copies the former employee's rows)."""
    from core.models import MstLocation, MstQualification
    from .views.prv_rig_exp import clean_experience
    from .views.qualifications import clean_qualification

    problems, quals, exps = [], None, None
    if isinstance(data.get("qualifications"), list):
        quals, seen = [], set()
        for n, row in enumerate(data["qualifications"], 1):
            attrs = {k: row.get(k) for k in QUAL_KEYS if k in row}
            errs = {}
            qid = _int(row.get("qualification"))
            qual = MstQualification.objects.filter(pk=qid).first() if qid else None
            if qual is None:
                errs["qualification"] = "Select the qualification."
            elif qid in seen:
                errs["qualification"] = "The same qualification is entered twice."
            seen.add(qid)
            loc_id = _int(row.get("location"))
            if loc_id and not MstLocation.objects.filter(pk=loc_id).exists():
                errs["location"] = "Select a valid location."
            for name, limit in (("institute_name", 50), ("remarks", 50), ("marks_obtained", 10)):
                if len(" ".join(str(row.get(name) or "").split())) > limit:
                    errs[name] = f"Can't be longer than {limit} characters."
            clean_qualification(attrs, errs)
            problems += [f"Qualification {n}: {msg}" for msg in errs.values()]
            quals.append({"qualification_id": qid, "location_id": loc_id or None, **{k: attrs.get(k) for k in ("completion_year", "institute_name", "marks_obtained", "remarks")}})
    if isinstance(data.get("prev_experience"), list):
        exps = []
        for n, row in enumerate(data["prev_experience"], 1):
            errs = {}
            rank = MstRank.objects.filter(pk=_int(row.get("rank"))).first() if _int(row.get("rank")) else None
            if rank is None:
                errs["rank"] = "Select the rank."
            rig = MstRig.objects.filter(pk=_int(row.get("rig"))).first() if _int(row.get("rig")) else None
            vals = {
                "rig_company_name": row.get("rig_company_name"), "rig": rig, "rig_name": row.get("rig_name"), "rig_location": row.get("rig_location"),
                "date_format": row.get("date_format") or None, "from_dt": _date(row.get("from_dt")), "to_dt": _date(row.get("to_dt")),
                "exp_years": _int(row.get("exp_years")), "exp_months": _int(row.get("exp_months")),
            }
            attrs = dict(vals)
            clean_experience(vals.get, attrs, errs)
            for name, limit in (("rig_company_name", 50), ("rig_name", 40), ("rig_location", 25)):
                if len(attrs.get(name) or "") > limit:
                    errs[name] = f"Can't be longer than {limit} characters."
            problems += [f"Experience {n}: {msg}" for msg in errs.values()]
            exps.append({**{k: attrs.get(k) for k in ("rig_company_name", "rig_name", "rig_location", "date_format", "from_dt", "to_dt", "exp_years", "exp_months")},
                         "rank_id": rank.pk if rank else None, "rig_id": rig.pk if rig else None, "rig_subtype_id": attrs["rig_subtype"].pk if attrs.get("rig_subtype") else None})
    return quals, exps, problems


# ── defaults for the Employee form ──────────────────────────────────────────────────────────────────────────────────────────────────────────

def default_cost_centre(rig_id):
    """The cost centre of this rig (each rig has one in the master); failing that, the one most employees of the rig are charged to today. Only pre-selects."""
    if not rig_id:
        return None
    own = MstCostCentre.objects.filter(rig_id=rig_id, cost_centre_active="Y").order_by("pk").first()
    if own:
        return own.pk
    from django.db.models import Count

    row = FsEmpToCcMapping.objects.filter(mapping_to__isnull=True, fs_emp__rig_id=rig_id).values("cost_centre_id").annotate(n=Count("pk")).order_by("-n").first()
    return row["cost_centre_id"] if row else None


def manpower_contract(rig_id, on):
    """The project contract the rig is working under on `on` (project contract detail: rig active from / to); the newest one if none covers that day.
    Inferred from legacy Manpower_Approval rows (706 of 913 equal this at the joining date; all 913 are a contract the rig is linked to)."""
    if not rig_id:
        return None
    from core.models import ProjectContractDtl

    rows = ProjectContractDtl.objects.filter(rig_id=rig_id)
    row = rows.filter(rig_active_from__lte=on).filter(rig_active_to__isnull=True).order_by("-rig_active_from").first() \
        or rows.filter(rig_active_from__lte=on, rig_active_to__gte=on).order_by("-rig_active_from").first() \
        or rows.order_by("-rig_active_from").first()
    return row.contract_id if row else None


def defaults_for(appl):
    """What the Employee form shows before HR changes anything, from the applicant and the approved offer letter."""
    letter = getattr(appl, "offer_letter", None)
    rig = letter.rig_site_mapping.rig if letter else None
    doj = letter.fs_offer_letter_doj if letter else None
    return {
        "fs_emp_doj": doj, "hire_dt": doj, "fs_category": appl.appl_fs_category_id, "rank": letter.rank_id if letter else appl.appl_rank_id, "emp_type": appl.appl_emp_type_id,
        "rig": rig.pk if rig else None, "cost_centre": default_cost_centre(rig.pk if rig else None), "crew_grp": None, "skill_category": None, "fs_emp_staff_id": None,
        "fs_emp_email_official": None, "fs_emp_temporary": appl.appl_temporary or "Y", "key_personnel": letter.key_personnel if letter else None,
        # a re-hire starts from the former employee's experience
        **{name: (getattr(appl.prv_fs_emp, name, None) or None) if appl.prv_fs_emp_id else None for name in EXPERIENCE_FLAGS},
        **starting_rows(appl),
    }


def starting_rows(appl):
    """The qualification and previous-experience rows the form starts with: a re-hire carries the former employee's rows; a new person starts with the one qualification
    from the applicant (if any). HR can change, add or remove rows before saving."""
    iso = lambda d: d.isoformat() if d else None
    if appl.prv_fs_emp_id:
        quals = [{"qualification": q.qualification_id, "completion_year": q.completion_year, "institute_name": q.institute_name, "location": q.location_id,
                  "marks_obtained": q.marks_obtained, "remarks": q.remarks} for q in FsQualification.objects.filter(fs_emp_id=appl.prv_fs_emp_id).order_by("pk")]
        exps = [{"rig_company_name": x.rig_company_name, "rank": x.rank_id, "rig": x.rig_id, "rig_name": x.rig_name, "rig_location": x.rig_location, "date_format": x.date_format,
                 "from_dt": iso(x.from_dt), "to_dt": iso(x.to_dt), "exp_years": x.exp_years, "exp_months": x.exp_months}
                for x in FsPrvRigEx.objects.filter(fs_emp_id=appl.prv_fs_emp_id).order_by("display_order", "pk")]
    else:
        quals = [{"qualification": appl.qualification_id, "completion_year": None, "institute_name": None, "location": None, "marks_obtained": None, "remarks": None}] if appl.qualification_id else []
        exps = []
    return {"qualifications": quals, "prev_experience": exps}


def pay_rows(letter):
    """(basic amount, [(component, amount, counts, shown, ...)], total) from the offer letter's components. Basic goes to the basic-pay table; zero amounts and the
    Basic row are not earnings rows."""
    basic, earnings = 0, []
    for c in letter.components.select_related("component").order_by("sort_order", "pk"):
        if c.amount <= 0:
            continue
        if c.component_id == BASIC_ED:
            basic = c.amount
        else:
            earnings.append(c)
    return basic, earnings, letter.salary_amt


# ── the rules ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def problems_for(appl, data, today=None):
    """Every reason this applicant cannot become an employee with these values, as sentences (legacy front-end and database rules from the Employee notes)."""
    today = today or date.today()
    out = []
    if appl.fs_emp_id or appl.fs_new_appl_status == "J":
        return ["This applicant has already joined."]
    if appl.fs_new_appl_status != "A":
        out.append("Only an applicant who has accepted the offer can be made an employee.")
    letter = getattr(appl, "offer_letter", None)
    if letter is None or letter.cr_status != "F" or letter.l1_approval_status != "A" or letter.response_status != "A":
        out.append("The applicant needs an approved offer letter that is marked as accepted.")
    doj, hire = data.get("fs_emp_doj"), data.get("hire_dt")
    if not doj:
        out.append("Enter the joining date.")
    else:
        if doj > _end_of_next_month(today):
            out.append("The joining date can be at most the end of next month.")
        if doj <= _plus_years(appl.fs_emp_dob, ADULT_YEARS):
            out.append(f"The joining date must be later than the date of birth plus {ADULT_YEARS} years.")
    if not hire:
        out.append("Enter the hire date.")
    elif doj and hire < doj:
        out.append("The hire date cannot be before the joining date.")
    if appl.fs_emp_dob >= today:
        out.append("The date of birth must be earlier than today.")
    if appl.marriage_dt and appl.marriage_dt <= appl.fs_emp_dob:
        out.append("The marriage date must be later than the date of birth.")
    if appl.gender not in ("M", "F"):
        out.append("Gender must be Male or Female.")
    if appl.pp_no and not re.fullmatch(r"[A-Za-z0-9]+", appl.pp_no):
        out.append("The passport number can have letters and numbers only.")
    if appl.pp_dt and not (appl.fs_emp_dob < appl.pp_dt < today):
        out.append("The passport date must be later than the date of birth and earlier than today.")
    if appl.pp_valid_till and appl.pp_dt and appl.pp_valid_till <= appl.pp_dt:
        out.append("The passport must be valid beyond its issue date.")
    if appl.pan_no and not re.fullmatch(r"[A-Za-z0-9]{10}", appl.pan_no):
        out.append("The PAN must be 10 letters and numbers.")
    if appl.aadhaar_no and not re.fullmatch(r"\d{12}", appl.aadhaar_no):
        out.append("The Aadhaar number must be 12 digits (this record holds more or other characters; correct it on the applicant first).")
    if len(appl.permanent_addr or "") > 100:
        out.append("The permanent address is longer than 100 characters, which the employee record allows. Shorten it on the applicant first.")
    mobile = re.sub(r"\D", "", appl.fs_emp_mobile_no or "")
    if appl.fs_emp_mobile_no and (len(mobile) < 10 or not re.fullmatch(r"[0-9/, ]+", appl.fs_emp_mobile_no)):
        out.append("The mobile number must have at least 10 digits (numbers, / and commas only).")
    for name in EXPERIENCE_FLAGS + ("key_personnel", "fs_emp_temporary"):
        if data.get(name) not in (None, "", "Y", "N"):
            out.append("Experience and other flags must be Yes or No.")
            break
    if data.get("fs_emp_staff_id") not in (None, "") and not str(data["fs_emp_staff_id"]).isdigit():
        out.append("The staff ID must be numbers only.")
    elif data.get("fs_emp_staff_id") not in (None, "") and MstFsEmployee.objects.filter(fs_emp_staff_id=int(data["fs_emp_staff_id"])).exists():
        out.append("Staff Id already exists.")
    for key, label in (("fs_category", "category"), ("rank", "rank"), ("emp_type", "employment type"), ("skill_category", "category of skill")):
        if not data.get(key):
            out.append(f"Select the {label}.")
    if data.get("skill_category") and data["skill_category"] not in ("H_S", "S", "S_S", "U_S"):
        out.append("Category of skill must be Highly Skilled, Skilled, Semi Skilled or Unskilled.")
    if not data.get("cost_centre"):
        out.append("Select the cost centre.")
    if letter is not None:
        basic, _, _ = pay_rows(letter)
        if basic <= 0:
            out.append("The offer letter has no Basic amount greater than zero.")
    rig_id, crew = data.get("rig"), data.get("crew_grp")
    if crew and rig_id and not MstCrewGrp.objects.filter(pk=crew, rig_id=rig_id).exists():
        out.append("That crew group belongs to another rig.")
    out += prepare_rows(data)[2]
    return out


# ── the transfer ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

def _clone(row, **overrides):
    """A new row with the values of `row` (every column except its key) and the given changes. Used for the re-hire copies."""
    values = {f.attname: getattr(row, f.attname) for f in row._meta.fields if not f.primary_key}
    values.update(overrides)
    return row.__class__.objects.create(**values)


def _copy_photo(appl, emp):
    """The applicant's photo becomes the employee's photo (media/fs_emp_photos/<id>_<n>.<ext>); returns the stored path or None."""
    import os
    import shutil

    from django.conf import settings

    from core.media_uploads import next_sequence

    src_rel = (appl.fs_emp_photo_path or "").strip()
    src = os.path.join(settings.MEDIA_ROOT, src_rel) if src_rel and not src_rel.startswith(("N/", "/", "http")) else ""
    if not src or not os.path.isfile(src):
        return None
    ext = os.path.splitext(src)[1].lower()
    folder = os.path.join(settings.MEDIA_ROOT, "fs_emp_photos")
    os.makedirs(folder, exist_ok=True)
    name = f"{emp.pk}_{next_sequence('fs_emp_photos', emp.pk)}{ext}"
    shutil.copyfile(src, os.path.join(folder, name))
    return f"fs_emp_photos/{name}"


def _copy_resume(appl, emp):
    """The applicant's CV becomes the employee's own resume file (a zip is opened so the file can be previewed); a re-hire without a CV of its own takes the
    former employee's resume. Returns the new path, or None when there is nothing to copy or the file can't be used (the employee then starts without a resume)."""
    import os

    from django.conf import settings

    from core.media_uploads import store_resume

    candidates = [appl.cv_path or ""]
    if appl.prv_fs_emp_id:
        candidates.append(MstFsEmployee.objects.filter(pk=appl.prv_fs_emp_id).values_list("dms_path_resume", flat=True).first() or "")
    for rel in candidates:
        if not rel or rel.startswith(("N/", "/", "http")):
            continue
        src = os.path.join(str(settings.MEDIA_ROOT), rel)
        if os.path.isfile(src):
            path, _error = store_resume(src, str(emp))
            if path:
                return path
    return None


def transfer(appl_id, data, user_id, request=None, today=None):
    """Makes the applicant an employee. `data` holds what HR confirms: fs_emp_doj, hire_dt, fs_category, rank, emp_type, rig, cost_centre, crew_grp, fs_emp_staff_id,
    fs_emp_email_official, fs_emp_temporary, key_personnel, skill_category, the six experience flags (vfd_rig_exp ... canrig_exp), confirm_ntbr, and the optional lists qualifications / prev_experience. Raises TransferError. Returns the new MstFsEmployee."""
    now = timezone.now()
    with transaction.atomic():
        appl = FsNewApplDtl.objects.select_for_update().select_related("offer_letter").get(pk=appl_id)
        problems = problems_for(appl, data, today)
        if problems:
            raise TransferError(problems)
        matches = ntbr_matches(appl.fs_emp_fname, appl.fs_emp_lname, appl.fs_emp_dob)
        if matches and not data.get("confirm_ntbr"):
            raise TransferError([f"Name and date of birth {appl.fs_emp_dob:%d/%m/%Y} are in the not-to-be-rehired list. Do you surely want to proceed?"], ntbr=matches)
        letter = appl.offer_letter
        doj = data["fs_emp_doj"]
        rig = MstRig.objects.filter(pk=data["rig"]).first() if data.get("rig") else None
        category, rank, emp_type = (MstFsCategory.objects.get(pk=data["fs_category"]), MstRank.objects.get(pk=data["rank"]), MstEmpType.objects.get(pk=data["emp_type"]))
        cost_centre = MstCostCentre.objects.get(pk=data["cost_centre"])

        emp = MstFsEmployee.objects.create(
            fs_emp_fname=appl.fs_emp_fname, fs_emp_mname=appl.fs_emp_mname, fs_emp_lname=appl.fs_emp_lname, permanent_addr=appl.permanent_addr,
            mailing_addr=appl.mailing_addr or None, emergency_addr=appl.emergency_addr or None, fs_emp_tel_no=appl.fs_emp_tel_no or None,
            fs_emp_mobile_no=appl.fs_emp_mobile_no or None, fs_emp_email_pers=appl.fs_emp_email_pers or None, fs_emp_email_official=data.get("fs_emp_email_official") or None,
            gender=appl.gender, blood_group=appl.blood_group, fs_emp_dob=appl.fs_emp_dob, fs_emp_pob=appl.fs_emp_pob, marital_status=appl.marital_status,
            marriage_dt=appl.marriage_dt, nationality=appl.nationality, home_town=appl.home_town, domicile_state=appl.domicile_state, religion=appl.religion,
            qualification=appl.qualification, pan_no=appl.pan_no or None, aadhaar_no=appl.aadhaar_no or None, area_of_interest=appl.area_of_interest,
            pp_no=appl.pp_no or None, pp_dt=appl.pp_dt, pp_country=appl.pp_country if appl.pp_no else None, pin_code=appl.pin_code, pp_place=appl.pp_place,
            pp_valid_till=appl.pp_valid_till, pp_ecnr=appl.pp_ecnr, fs_emp_staff_id=data.get("fs_emp_staff_id") or None, fs_emp_doj=doj, hire_dt=data["hire_dt"],
            fs_category=category, rank=rank, emp_type=emp_type, rig=rig, key_personnel=data.get("key_personnel") or None, skill_category=data.get("skill_category") or None,
            **{name: data.get(name) or None for name in EXPERIENCE_FLAGS},
            fs_emp_temporary=data.get("fs_emp_temporary") or "Y", fs_emp_active="Y", cr_user_id=user_id, cr_dt=now,
        )
        resume = _copy_resume(appl, emp)
        if resume:
            emp.dms_path_resume = resume
            emp.save(update_fields=["dms_path_resume"])
        photo = _copy_photo(appl, emp)
        if photo:
            emp.fs_emp_photo_path = photo
            emp.save(update_fields=["fs_emp_photo_path"])

        # Trigger Trg_MFSEMP_INS_INTO_CS_SD_AFT_INS: current status and the first service line.
        FsEmpCurStatus.objects.create(
            fs_emp=emp, fs_category=category, rank=rank, emp_type=emp_type, serv_type_id=ONBOARD_TYPE, serv_subtype_id=ONBOARD_SUBTYPE, serv_subtype_from=doj, appx_end_dt=doj,
            rig=rig, cur_rank_from=doj, wage_process_dt=doj - timedelta(days=1), fs_emp_active="Y",
        )
        ServiceDetails.objects.create(
            fs_emp=emp, serv_subtype_from=doj, rank=rank, serv_type_id=ONBOARD_TYPE, serv_subtype_id=ONBOARD_SUBTYPE, rig=rig, emp_type=emp_type, fs_category=category,
        )

        # Pay (inferred from legacy rows): basic in its own table; every other non-zero component an earnings row (monthly, by salary, from the joining date);
        # counted ones are in the CTC, shown-but-not-counted ones carry the "show amount as text" flag; the Cost to Company row holds the letter's total.
        basic, earnings, total = pay_rows(letter)
        currency = USD if "USD" in (emp_type.emp_type_name or "").upper() else INR
        FsBasicDtl.objects.create(
            fs_emp=emp, rank=rank, fs_category=category, emp_type=emp_type, basic_from=doj, basic_amt=basic, currency_id=currency, upgrade_dt=doj, cr_user_id=user_id, cr_dt=now,
        )

        def ed_row(ed_id, amount, counted, shown):
            MstFsEmpEdValue.objects.create(
                fs_emp=emp, ed_id=ed_id, serv_type_id=ONBOARD_TYPE, serv_subtype_id=ONBOARD_SUBTYPE, trn_type="P", percent_of_basic=0, ed_amt=amount, payment_frequency="M",
                trn_thru="S", fs_emp_ed_value_order=1, fs_emp_ed_value_from=doj, upgrade_dt=doj, include_in_ctc="Y" if counted else "",
                display_amt_text_msg="Y" if (shown and not counted) else "", cr_user_id=user_id, cr_dt=now,
            )

        for c in earnings:
            ed_row(c.component_id, c.amount, c.counts_in_total == "Y", c.show_in_letter == "Y")
        ed_row(CTC_ED, total, False, False)

        if data.get("crew_grp") and rig:
            CrewGrpDtl.objects.create(fs_emp=emp, rig=rig, crew_grp_id=data["crew_grp"], crew_grp_from=doj, cr_user_id=user_id, cr_dt=now)
        FsEmpToCcMapping.objects.create(fs_emp=emp, cost_centre=cost_centre, mapping_from=doj, cr_user_id=user_id, cr_dt=now)
        contract_id = manpower_contract(rig.pk if rig else None, doj)
        if rig and contract_id:
            ManpowerApproval.objects.create(
                fs_emp=emp, prj_contract_id=contract_id, rig=rig, rank=rank, doc_submitted="", cr_user_id=user_id, cr_dt=now.date(),
            )
        FsPpCdcScan.objects.create(  # "N" in front means no file uploaded yet (legacy convention)
            fs_emp=emp, fs_pp_scan_path=f"N/Images/Fs_Emp_Pp/{emp.pk}.jpg", fs_cdc_scan_path=f"N/Images/Fs_Emp_Cdc/{emp.pk}.jpg", mod_user_id=user_id, mod_dt=now,
        )

        former_id = appl.prv_fs_emp_id
        quals, exps, _ = prepare_rows(data)
        official = FsOfficialInfo.objects.filter(fs_emp_id=former_id).first() if former_id else None
        if official:
            _clone(official, fs_emp_id=emp.pk, mod_user_id=user_id, mod_dt=now)
        else:
            FsOfficialInfo.objects.create(fs_emp=emp, vpf_rate=0)
        if former_id:
            for model in REHIRE_COPIES:
                if (model is FsQualification and quals is not None) or (model is FsPrvRigEx and exps is not None):
                    continue  # the form carried these rows (the former employee's, as edited), so they are written below instead
                for row in model.objects.filter(fs_emp_id=former_id).order_by("pk"):
                    over = {"fs_emp_id": emp.pk, "cr_user_id": user_id, "cr_dt": now}
                    cloned = _clone(row, **{k: v for k, v in over.items() if k in {f.attname for f in model._meta.fields}})
                    if model is FsCertificates:
                        deactivate_expired_older(emp.pk, cloned.cert_id, cloned.pk)  # the legacy trigger fires on each inserted certificate
            other = FsOtherDtl.objects.filter(fs_emp_id=former_id).first()
            if other:
                _clone(other, fs_emp_id=emp.pk, cr_user_id=user_id, cr_dt=now)

        for q in quals or []:
            FsQualification.objects.create(fs_emp_id=emp.pk, cr_user_id=user_id, cr_dt=now, **q)
        for n, x in enumerate(exps or [], 1):
            FsPrvRigEx.objects.create(fs_emp_id=emp.pk, display_order=n, cr_user_id=user_id, cr_dt=now, **x)

        old_status = appl.fs_new_appl_status
        appl.fs_new_appl_status, appl.fs_emp_id, appl.mod_user_id, appl.mod_dt = "J", emp.pk, user_id, now
        appl.save(update_fields=["fs_new_appl_status", "fs_emp", "mod_user_id", "mod_dt"])

    _audit.record_action(request, "create", ENTITY, emp.pk, str(emp), {"fs_new_appl_id": {"old": None, "new": appl.pk}}, target=emp,
                         note=f"Joined from applicant {appl.pk}" + (f", re-hire of employee {former_id}" if former_id else "") + ".")
    _audit.record_action(request, "update", "hr.fs_applicants", appl.pk, str(appl), {"fs_new_appl_status": {"old": old_status, "new": "J"}, "fs_emp": {"old": None, "new": emp.pk}},
                         target=appl, note="Made an employee.")
    return emp
