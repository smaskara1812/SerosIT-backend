"""HR models: straight copies of the legacy HR tables, in this one file.

Same names as legacy, lower case (the legacy HR tables are already prefixed hr_):

    legacy hr_Mst_NonEmployee  ->  class MstNonEmployee, db_table = "hr_mst_nonemployee"
    legacy Emp_Id              ->  emp_id

Every model sets db_table explicitly, lower case, starting with "hr_" (a legacy HR-area table that has no hr_ prefix gets one, so it can
never clash with a core table). Link to core tables with a string, for example models.ForeignKey("core.MstUser", ...).
"""

from django.db import models  # noqa: F401


class CandidateInterviewHdr(models.Model):
    """Candidate Interview Details (legacy eos.Candidate_Interview_Hdr): one row per candidate interviewed for a crew post.

    Entered by HR on the page, or by the candidate through an invite link (later). Rules (also enforced by the serializer):
    date of birth makes the person at least 18, experience in the current post is not more than total experience, Suitable_For_Role is
    Y or N, Hiring_Status is N (new, the default), R (rejected), S (selected) or O (on hold), and the interview date is not in the future.
    The resume file is stored under media/candidate_resumes/ and candidate_cert_path holds its relative path.
    candidate_submitted_dt is new (not in legacy): set when the candidate submits the form himself; the list shows a "New" badge for 24 hours.
    """

    candidate_interview_hdr_id = models.AutoField(primary_key=True)
    candidate_fname = models.CharField(max_length=20)
    candidate_mname = models.CharField(max_length=20, null=True, blank=True)
    candidate_lname = models.CharField(max_length=20)
    present_addr = models.CharField(max_length=100, null=True, blank=True)
    permanent_addr = models.CharField(max_length=100, null=True, blank=True)
    father_name = models.CharField(max_length=40, null=True, blank=True)
    nationality = models.CharField(max_length=25, null=True, blank=True)
    designated_post = models.CharField(max_length=25, null=True, blank=True)
    edu_qualification = models.CharField(max_length=200, null=True, blank=True)
    candidate_dob = models.DateField(null=True, blank=True)
    email_id = models.CharField(max_length=40)
    mobile_no = models.CharField(max_length=10)
    rig = models.ForeignKey("core.MstRig", db_column="rig_id", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    tot_experience_yrs = models.PositiveSmallIntegerField(null=True, blank=True)
    tot_experience_mths = models.PositiveSmallIntegerField(null=True, blank=True)
    exp_in_curr_pos_yrs = models.PositiveSmallIntegerField(null=True, blank=True)
    exp_in_curr_pos_mths = models.PositiveSmallIntegerField(null=True, blank=True)
    interview_dt = models.DateField(null=True, blank=True)
    rank = models.ForeignKey("core.MstRank", db_column="rank_id", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    candidate_cert_path = models.CharField(max_length=200, blank=True, default="")
    recruitment_source = models.CharField(max_length=50, null=True, blank=True)
    hiring_reccomendation = models.CharField(max_length=75, null=True, blank=True)
    overall_performance = models.PositiveSmallIntegerField(null=True, blank=True)
    suitable_for_role = models.CharField(max_length=1, null=True, blank=True)
    additional_notes = models.CharField(max_length=200, null=True, blank=True)
    hiring_status = models.CharField(max_length=1, default="N")
    candidate_submitted_dt = models.DateTimeField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_candidate_interview_hdr"
        constraints = [
            models.CheckConstraint(condition=models.Q(suitable_for_role__isnull=True) | models.Q(suitable_for_role__in=["Y", "N"]), name="hr_cand_suitable_yn"),
            models.CheckConstraint(condition=models.Q(hiring_status__in=["N", "R", "S", "O"]), name="hr_cand_hiring_status"),
        ]

    def __str__(self):
        return " ".join(p for p in (self.candidate_fname, self.candidate_mname, self.candidate_lname) if p)


class CandidateTrainingDtl(models.Model):
    """Trainings and certificates a candidate holds (legacy eos.Candidate_Training_Dtl)."""

    candidate_train_dtl_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(CandidateInterviewHdr, db_column="candidate_interview_hdr_id", on_delete=models.CASCADE, related_name="trainings")
    training_type = models.CharField(max_length=50)
    training_agency = models.CharField(max_length=75)
    training_cert_no = models.CharField(max_length=25)
    training_cert_dt = models.DateField()
    cert_valid_from_dt = models.DateField()
    cert_valid_to_dt = models.DateField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_candidate_training_dtl"


class CandidateExperienceDtl(models.Model):
    """A candidate's earlier jobs (legacy eos.Candidate_Experience_Dtl). Years and months are worked out from the two dates."""

    candidate_exp_dtl_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(CandidateInterviewHdr, db_column="candidate_interview_hdr_id", on_delete=models.CASCADE, related_name="experiences")
    exp_from_dt = models.DateField()
    exp_to_dt = models.DateField()
    exp_years = models.PositiveSmallIntegerField()
    exp_months = models.PositiveSmallIntegerField()
    company_name = models.CharField(max_length=100)
    designation = models.CharField(max_length=25)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_candidate_experience_dtl"


class CandidateInterviewCompetency(models.Model):
    """Interviewer ratings per competency for a candidate (legacy eos.Candidate_Interview_Competency). Shown read-only for now."""

    candidate_interview_comp_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(CandidateInterviewHdr, db_column="candidate_interview_hdr_id", on_delete=models.CASCADE, related_name="competencies")
    department = models.ForeignKey("core.MstDepartment", db_column="dept_id", on_delete=models.PROTECT, related_name="+")
    interviewer = models.ForeignKey("core.MstInterviewer", db_column="interviewer_id", on_delete=models.PROTECT, related_name="+")
    competency = models.ForeignKey("core.MstCompetency", db_column="competency_id", on_delete=models.PROTECT, related_name="+")
    rating = models.PositiveSmallIntegerField()
    remarks = models.CharField(max_length=75, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_candidate_interview_competency"
        constraints = [models.CheckConstraint(condition=models.Q(rating__gte=1) & models.Q(rating__lte=3), name="hr_cand_comp_rating_1_3")]


class CandidateInvite(models.Model):
    """An invitation for one person to fill in the Candidate Interview form himself (no legacy table; new in this system).

    HR creates it with a name and ONE email address. The link carries a random token; only its SHA-256 is stored, so the table never holds a usable
    link. The candidate opens the link, asks for a code that is mailed to the invited address, enters it, and fills the form in steps. What he has
    typed is kept as private JSON in `draft` (not in the candidate tables) until he presses Submit; then the candidate rows are created and the
    draft is cleared. The code (also stored only as a hash) lives 10 minutes, may be sent 3 times an hour and tried 5 times, then the invite locks.
    """

    candidate_invite_id = models.AutoField(primary_key=True)
    token_hash = models.CharField(max_length=64, unique=True)
    candidate_name = models.CharField(max_length=60)
    email_id = models.CharField(max_length=40)
    expires_dt = models.DateTimeField()
    opened_dt = models.DateTimeField(null=True, blank=True)
    verified_dt = models.DateTimeField(null=True, blank=True)
    submitted_dt = models.DateTimeField(null=True, blank=True)
    cancelled_dt = models.DateTimeField(null=True, blank=True)
    hdr = models.ForeignKey(CandidateInterviewHdr, db_column="candidate_interview_hdr_id", on_delete=models.SET_NULL, null=True, blank=True, related_name="invites")
    otp_hash = models.CharField(max_length=64, blank=True, default="")
    otp_expires_dt = models.DateTimeField(null=True, blank=True)
    otp_sent_count = models.PositiveSmallIntegerField(default=0)
    otp_window_start = models.DateTimeField(null=True, blank=True)
    otp_attempts = models.PositiveSmallIntegerField(default=0)
    locked = models.BooleanField(default=False)
    session_nonce = models.CharField(max_length=32, blank=True, default="")
    draft = models.TextField(blank=True, default="")
    draft_version = models.PositiveIntegerField(default=0)
    draft_saved_dt = models.DateTimeField(null=True, blank=True)
    resume_path = models.CharField(max_length=200, blank=True, default="")
    last_mail_dt = models.DateTimeField(null=True, blank=True)
    resend_count = models.PositiveSmallIntegerField(default=0)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_candidate_invite"


class FsNewApplDtl(models.Model):
    """Applicants (legacy eos.Fs_New_Appl_Dtl): one row per person who applied for a field-staff (crew) job. Rig Personnel > New Joinee Workflow > Applicants.

    Differences from legacy: the five CDC columns (number, date, country, place, valid till) are not carried, by decision; `cv_path` is new (legacy kept the CV as
    Images/Fs_Emp_CV/<id>.zip with no column). Rules (serializer, hr/views/applicants.py): date of birth makes the person at least 15 and is in the past, the
    application date is not in the future, gender M or F, marital status Unmarried or Married (a marriage date for Married), a user may only work with the FS
    categories he is mapped to. Status is N (new, the default), C (closed), R (rejected), A (accepted: set when the offer letter is marked Accepted) or J (joined); only the hiring flow moves it. In the legacy copy a new
    applicant's N was stored blank, so the import turns blank into N (and the two lower-case "c" into C).
    """

    fs_new_appl_id = models.AutoField(primary_key=True)
    fs_new_appl_no = models.IntegerField()
    fs_new_appl_dt = models.DateField()
    fs_emp_fname = models.CharField(max_length=30, null=True, blank=True)
    fs_emp_mname = models.CharField(max_length=30, null=True, blank=True)
    fs_emp_lname = models.CharField(max_length=30)
    fathers_name = models.CharField(max_length=60, null=True, blank=True)
    permanent_addr = models.CharField(max_length=125)
    mailing_addr = models.CharField(max_length=100)
    emergency_addr = models.CharField(max_length=100, null=True, blank=True)
    fs_emp_tel_no = models.CharField(max_length=25, null=True, blank=True)
    fs_emp_mobile_no = models.CharField(max_length=25, null=True, blank=True)
    fs_emp_email_pers = models.CharField(max_length=40)
    gender = models.CharField(max_length=1)
    blood_group = models.CharField(max_length=10, null=True, blank=True)
    fs_emp_dob = models.DateField()
    fs_emp_pob = models.CharField(max_length=20, null=True, blank=True)
    marital_status = models.CharField(max_length=10, null=True, blank=True)
    marriage_dt = models.DateField(null=True, blank=True)
    nationality = models.ForeignKey("core.MstCountry", db_column="nationality_id", on_delete=models.PROTECT, related_name="+")
    home_town = models.ForeignKey("core.MstLocation", db_column="home_town_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    domicile_state = models.ForeignKey("core.MstCountryState", db_column="domicile_state_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    religion = models.CharField(max_length=20, null=True, blank=True)
    qualification = models.ForeignKey("core.MstQualification", db_column="qualification_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    pan_no = models.CharField(max_length=10, null=True, blank=True)
    aadhaar_no = models.CharField(max_length=20, null=True, blank=True)
    area_of_interest = models.CharField(max_length=15, null=True, blank=True)
    fs_emp_photo_path = models.CharField(max_length=100, null=True, blank=True)
    cv_path = models.CharField(max_length=100, null=True, blank=True)
    pp_no = models.CharField(max_length=15, null=True, blank=True)
    pp_dt = models.DateField(null=True, blank=True)
    pp_country = models.ForeignKey("core.MstCountry", db_column="pp_country_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    pin_code = models.CharField(max_length=10, null=True, blank=True)
    pp_place = models.ForeignKey("core.MstLocation", db_column="pp_place_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    pp_valid_till = models.DateField(null=True, blank=True)
    pp_ecnr = models.CharField(max_length=1, null=True, blank=True)
    appl_fs_category = models.ForeignKey("core.MstFsCategory", db_column="appl_fs_category_id", on_delete=models.PROTECT, related_name="+")
    appl_rank = models.ForeignKey("core.MstRank", db_column="appl_rank_id", on_delete=models.PROTECT, related_name="+")
    appl_emp_type = models.ForeignKey("core.MstEmpType", db_column="appl_emp_type_id", on_delete=models.PROTECT, related_name="+")
    appl_temporary = models.CharField(max_length=1, null=True, blank=True)
    fs_new_appl_status = models.CharField(max_length=1, default="N")
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    prv_fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="prv_fs_emp_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_new_appl_dtl"
        constraints = [
            models.CheckConstraint(condition=models.Q(fs_new_appl_status__in=["N", "C", "R", "A", "J"]), name="hr_fs_appl_status"),
            models.CheckConstraint(condition=models.Q(gender__in=["M", "F"]), name="hr_fs_appl_gender"),
        ]

    def __str__(self):
        return " ".join(p for p in (self.fs_emp_fname, self.fs_emp_mname, self.fs_emp_lname) if p and p.strip())


class FsOfferLetter(models.Model):
    """The offer letter of an applicant (legacy eos.Fs_Offer_Letter, one row per applicant): the header. The pay is in FsOfferLetterComponent rows (components come from core.MstEd) and
    salary_amt is the total the components must add up to. Creator and approver steps: cr_status N/F (creator finalised), l1_approval_status N/A/R
    (level 1 approver). offer_letter_status N new, S sent, C changed, R resent; response_status N, A accepted, D declined, C closed (the response
    is passed on to the applicant's status). The signer (authority) is a user; legacy kept an employee id."""

    fs_new_appl = models.OneToOneField(FsNewApplDtl, db_column="fs_new_appl_id", primary_key=True, on_delete=models.CASCADE, related_name="offer_letter")
    fs_offer_letter_dt = models.DateField()
    rank = models.ForeignKey("core.MstRank", db_column="rank_id", on_delete=models.PROTECT, related_name="+")
    rank_to_grade_id = models.IntegerField(null=True, blank=True)
    rig_site_mapping = models.ForeignKey("core.RigSiteMapping", db_column="rig_site_mapping_id", on_delete=models.PROTECT, related_name="+")
    contact_person = models.CharField(max_length=50, null=True, blank=True)
    contact_tel_no = models.CharField(max_length=25, null=True, blank=True)
    fs_offer_letter_doj = models.DateField()
    contract_end_dt = models.DateField()
    salary_amt = models.IntegerField()
    included_pf = models.CharField(max_length=1, null=True, blank=True)
    on_off_desc = models.CharField(max_length=1000, null=True, blank=True)
    on_days = models.IntegerField(null=True, blank=True)
    off_days = models.IntegerField(null=True, blank=True)
    travel_eligibility = models.ForeignKey("core.TravelEligibility", db_column="travel_eligibility_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    travel_class = models.CharField(max_length=325, null=True, blank=True)
    authority_user = models.ForeignKey("core.MstUser", db_column="authority_user_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    authority_designation = models.CharField(max_length=50, null=True, blank=True)
    key_personnel = models.CharField(max_length=1, null=True, blank=True)
    company = models.ForeignKey("core.MstCompany", db_column="company_id", on_delete=models.PROTECT, related_name="+")
    rig_location = models.CharField(max_length=50, null=True, blank=True)
    offer_letter_status = models.CharField(max_length=1, blank=True, default="")
    response_status = models.CharField(max_length=1, blank=True, default="")
    cr_status = models.CharField(max_length=1, null=True, blank=True)
    l1_approval_status = models.CharField(max_length=1, null=True, blank=True)
    l1_approval_dt = models.DateField(null=True, blank=True)
    l1_user_id = models.IntegerField(null=True, blank=True)
    opened_for_revision_by = models.IntegerField(null=True, blank=True)
    opened_for_revision_dt = models.DateField(null=True, blank=True)  # a date, like the other approval pages (core/approvals.py writes dates)
    revision_note = models.CharField(max_length=500, null=True, blank=True)  # new: why the approver sent the letter back
    auto_closed_dt = models.DateTimeField(null=True, blank=True)  # new: set when the system closed the letter for inactivity (hr/offer_letter_autoclose.py)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_offer_letter"


class FsOfferLetterComponent(models.Model):
    """One pay component of an offer letter: the amount, whether it counts toward the letter's total salary, and whether it is shown in the letter.
    Replaces the legacy money columns (Basic_Salary, HRA, PF_Emplr, Camp_Allow ...)."""

    id = models.AutoField(primary_key=True)
    offer_letter = models.ForeignKey(FsOfferLetter, db_column="fs_new_appl_id", on_delete=models.CASCADE, related_name="components")
    component = models.ForeignKey("core.MstEd", db_column="component_id", on_delete=models.PROTECT, related_name="letter_rows")  # the pay component (Masters > Earnings and Deductions)
    amount = models.IntegerField(default=0)
    counts_in_total = models.CharField(max_length=1, default="Y")
    show_in_letter = models.CharField(max_length=1, default="Y")
    sort_order = models.SmallIntegerField(default=0)

    class Meta:
        db_table = "hr_fs_offer_letter_component"
        constraints = [
            models.UniqueConstraint(fields=["offer_letter", "component"], name="hr_offer_comp_unique"),
            models.CheckConstraint(condition=models.Q(counts_in_total__in=["Y", "N"]), name="hr_offer_comp_counts_y_n"),
            models.CheckConstraint(condition=models.Q(show_in_letter__in=["Y", "N"]), name="hr_offer_comp_show_y_n"),
        ]


class CtrlNtbrFs(models.Model):
    """The "not to be rehired" register for field staff (legacy dbo.Ctrl_Ntbr_Fs, 101 rows; business system 6 is the oilfield services one). The Applicants page
    warns when a new applicant matches a person here by date of birth and a name. Read only."""

    ntbr_fs_id = models.AutoField(primary_key=True)
    fs_emp_id = models.IntegerField()  # most rows belong to the other business system, whose employees are not in this app: no foreign key
    ntbr_fs_cdc_no = models.CharField(max_length=15)
    pan = models.CharField(max_length=10, null=True, blank=True)
    ntbr_fs_dob = models.DateField()
    ntbr_cnfm_dt = models.DateField()
    remark = models.CharField(max_length=150)
    ntbr_approved_by = models.CharField(max_length=150)
    business_system_id = models.IntegerField()
    ntbr_scan_path = models.CharField(max_length=65)
    ntbr_rejoin = models.CharField(max_length=1, blank=True, default="")
    ntbr_rejoin_remark = models.CharField(max_length=150, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_ctrl_ntbr_fs"


class FsOfferLetterAcceptance(models.Model):
    """How an applicant accepted (or declined) his offer letter. One row per attempt, newest last. New in this system (legacy only had the Response_Status flag).

    method E: HR mailed a signing link. The applicant opens it, confirms an e-mailed code, reads the letter, signs on screen and accepts. The row keeps the
    link (only its SHA-256 is stored), the code state, a copy of the letter he was shown (pdf_path, pdf_sha256), the terms he accepted (mitc_version + mitc_text),
    his signature, typed name, device and address, and a certificate PDF (signed_pdf_path). state: S link sent and live, A accepted, D declined, X cancelled
    (replaced by a newer link, the letter was revised or answered by HR, or HR cancelled it).
    method M: HR recorded the acceptance by hand for an applicant who cannot sign on screen (about 5 in 100); manual_reason says why, manual_note and an optional
    scan (manual_scan_path) are the evidence. state is A.
    Acceptance sets the letter's response to Accepted and the applicant to A, exactly as HR choosing Accepted on the Offer Letter page does (hr/offer_acceptance.py)."""

    id = models.AutoField(primary_key=True)
    offer_letter = models.ForeignKey(FsOfferLetter, db_column="fs_new_appl_id", on_delete=models.CASCADE, related_name="acceptances")
    method = models.CharField(max_length=1)
    state = models.CharField(max_length=1)
    token_hash = models.CharField(max_length=64, blank=True, default="", db_index=True)
    email_id = models.CharField(max_length=60, blank=True, default="")
    expires_dt = models.DateTimeField(null=True, blank=True)
    opened_dt = models.DateTimeField(null=True, blank=True)
    verified_dt = models.DateTimeField(null=True, blank=True)
    last_mail_dt = models.DateTimeField(null=True, blank=True)
    otp_hash = models.CharField(max_length=64, blank=True, default="")
    otp_expires_dt = models.DateTimeField(null=True, blank=True)
    otp_sent_count = models.IntegerField(default=0)
    otp_window_start = models.DateTimeField(null=True, blank=True)
    otp_attempts = models.IntegerField(default=0)
    locked = models.BooleanField(default=False)
    session_nonce = models.CharField(max_length=16, blank=True, default="")
    mitc_version = models.CharField(max_length=30, blank=True, default="")
    mitc_text = models.TextField(blank=True, default="")
    pdf_path = models.CharField(max_length=120, blank=True, default="")
    pdf_sha256 = models.CharField(max_length=64, blank=True, default="")
    response_dt = models.DateTimeField(null=True, blank=True)
    typed_name = models.CharField(max_length=100, blank=True, default="")
    signature_path = models.CharField(max_length=120, blank=True, default="")
    signed_pdf_path = models.CharField(max_length=120, blank=True, default="")
    signed_letter_path = models.CharField(max_length=120, blank=True, default="")  # the mailed letter with the applicant's signature and date stamped on its signature line
    ip_address = models.CharField(max_length=45, blank=True, default="")
    user_agent = models.CharField(max_length=255, blank=True, default="")
    decline_reason = models.CharField(max_length=500, blank=True, default="")
    manual_reason = models.CharField(max_length=20, blank=True, default="")
    manual_note = models.CharField(max_length=500, blank=True, default="")
    manual_scan_path = models.CharField(max_length=120, blank=True, default="")
    cr_user_id = models.IntegerField(null=True, blank=True)
    cr_dt = models.DateTimeField()

    class Meta:
        db_table = "hr_fs_offer_letter_acceptance"
        constraints = [
            models.CheckConstraint(condition=models.Q(method__in=["E", "M"]), name="hr_offer_acc_method"),
            models.CheckConstraint(condition=models.Q(state__in=["S", "A", "D", "X"]), name="hr_offer_acc_state"),
        ]


# ── Employee module (legacy eos tables, copied as they are; the legacy primary keys are kept) ─────────────────────────────────────────────


class ManpowerApproval(models.Model):
    """Manpower approval: the client's approval of a person for a rig and rank (legacy Manpower_Approval)."""

    manpower_approval_id = models.AutoField(primary_key=True)
    prj_contract = models.ForeignKey("core.ProjectContract", db_column="prj_contract_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey("core.MstRig", db_column="rig_id", on_delete=models.PROTECT, related_name="+")
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    rank = models.ForeignKey("core.MstRank", db_column="rank_id", on_delete=models.PROTECT, related_name="+")
    doc_submitted = models.CharField(max_length=1, null=True, blank=True)
    doc_submitted_dt = models.DateField(null=True, blank=True)
    client_approval_dt = models.DateField(null=True, blank=True)
    remarks = models.CharField(max_length=75, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "hr_manpower_approval"



class FsBasicDtl(models.Model):
    """Basic pay history of an employee, one row per period (legacy Fs_Basic_Dtl)."""

    fs_basic_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    rank = models.ForeignKey("core.MstRank", db_column="rank_id", on_delete=models.PROTECT, related_name="+")
    rank_to_grade_id = models.IntegerField(null=True, blank=True)
    fs_category = models.ForeignKey("core.MstFsCategory", db_column="fs_category_id", on_delete=models.PROTECT, related_name="+")
    emp_type = models.ForeignKey("core.MstEmpType", db_column="emp_type_id", on_delete=models.PROTECT, related_name="+")
    basic_from = models.DateField()
    basic_amt = models.IntegerField()
    currency = models.ForeignKey("core.MstCurrency", db_column="currency_id", on_delete=models.PROTECT, related_name="+")
    basic_to = models.DateField(null=True, blank=True)
    upgrade_dt = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_basic_dtl"



class MstFsEmpEdValue(models.Model):
    """Earnings and deductions of an employee, one row per component and period (legacy Mst_Fs_Emp_ED_Value)."""

    fs_emp_ed_value_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    ed = models.ForeignKey("core.MstEd", db_column="ed_id", on_delete=models.PROTECT, related_name="+")
    serv_type = models.ForeignKey("core.MstServType", db_column="serv_type_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    serv_subtype = models.ForeignKey("core.MstServSubtype", db_column="serv_subtype_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    trn_type = models.CharField(max_length=1)
    percent_of_basic = models.DecimalField(max_digits=5, decimal_places=2)
    ed_amt = models.IntegerField()
    payment_frequency = models.CharField(max_length=1)
    trn_thru = models.CharField(max_length=1)
    fs_emp_ed_value_order = models.IntegerField()
    fs_emp_ed_value_from = models.DateField()
    fs_emp_ed_value_to = models.DateField(null=True, blank=True)
    upgrade_dt = models.DateField()
    include_in_ctc = models.CharField(max_length=1, null=True, blank=True)
    display_amt_text_msg = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_mst_fs_emp_ed_value"



class CrewGrpRotation(models.Model):
    """Crew group on/off dates: which group relieves which (legacy Crew_Grp_Rotation)."""

    crew_grp_rotation_id = models.AutoField(primary_key=True)
    crew_grp = models.ForeignKey("core.MstCrewGrp", db_column="crew_grp_id", on_delete=models.PROTECT, related_name="+")
    relieving_crew_grp = models.ForeignKey("core.MstCrewGrp", db_column="relieving_crew_grp_id", on_delete=models.PROTECT, related_name="+")
    crew_grp_on_dt = models.DateField()
    crew_grp_off_dt = models.DateField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_crew_grp_rotation"



class CrewGrpDtl(models.Model):
    """The crew group an employee belongs to, per period (legacy Crew_Grp_Dtl)."""

    crew_grp_dtl_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey("core.MstRig", db_column="rig_id", on_delete=models.PROTECT, related_name="+")
    crew_grp = models.ForeignKey("core.MstCrewGrp", db_column="crew_grp_id", on_delete=models.PROTECT, related_name="+")
    crew_grp_from = models.DateField()
    crew_grp_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_crew_grp_dtl"



class FsEmpToCcMapping(models.Model):
    """The cost centre an employee is charged to, per period (legacy Fs_Emp_To_CC_Mapping)."""

    fs_emp_to_cc_map_id = models.AutoField(primary_key=True)
    cost_centre = models.ForeignKey("core.MstCostCentre", db_column="cost_centre_id", on_delete=models.PROTECT, related_name="+")
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    mapping_from = models.DateField()
    mapping_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_emp_to_cc_mapping"



class ServiceDetails(models.Model):
    """Service history of an employee: rank, service type and rig per period (legacy Service_Details)."""

    serv_dtl_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    serv_subtype_from = models.DateField()
    rank = models.ForeignKey("core.MstRank", db_column="rank_id", on_delete=models.PROTECT, related_name="+")
    serv_type = models.ForeignKey("core.MstServType", db_column="serv_type_id", on_delete=models.PROTECT, related_name="+")
    serv_subtype = models.ForeignKey("core.MstServSubtype", db_column="serv_subtype_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey("core.MstRig", db_column="rig_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    emp_type = models.ForeignKey("core.MstEmpType", db_column="emp_type_id", on_delete=models.PROTECT, related_name="+")
    fs_category = models.ForeignKey("core.MstFsCategory", db_column="fs_category_id", on_delete=models.PROTECT, related_name="+")
    serv_subtype_to = models.DateField(null=True, blank=True)
    no_of_days = models.IntegerField(null=True, blank=True)
    appx_end_dt = models.DateField(null=True, blank=True)
    serv_dtl_remarks = models.CharField(max_length=350, null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_service_details"



class FsPpCdcScan(models.Model):
    """Paths of the passport and CDC scans of an employee (legacy Fs_PP_CDC_Scan)."""

    fs_emp = models.OneToOneField("core.MstFsEmployee", db_column="fs_emp_id", primary_key=True, on_delete=models.CASCADE, related_name="+")
    fs_pp_scan_path = models.CharField(max_length=50)
    fs_cdc_scan_path = models.CharField(max_length=50)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_pp_cdc_scan"



class FsOfficialInfo(models.Model):
    """Bank and statutory details of an employee (legacy Fs_Official_Info). SENSITIVE: bank accounts and PAN."""

    fs_emp = models.OneToOneField("core.MstFsEmployee", db_column="fs_emp_id", primary_key=True, on_delete=models.CASCADE, related_name="+")
    pan = models.CharField(max_length=10, null=True, blank=True)
    vpf_rate = models.DecimalField(max_digits=5, decimal_places=2)
    bank_id_1 = models.IntegerField(null=True, blank=True)
    bank_name_1 = models.CharField(max_length=60, null=True, blank=True)
    bank_br_id_1 = models.IntegerField(null=True, blank=True)
    bank_br_name_1 = models.CharField(max_length=100, null=True, blank=True)
    swift_id_1 = models.CharField(max_length=12, null=True, blank=True)
    ifsc_code_1 = models.CharField(max_length=12, null=True, blank=True)
    iban_cpf_no_1 = models.CharField(max_length=30, null=True, blank=True)
    correspondent_bank_1 = models.CharField(max_length=75, null=True, blank=True)
    intermediary_id_1 = models.CharField(max_length=12, null=True, blank=True)
    sort_code_1 = models.CharField(max_length=10, null=True, blank=True)
    bank_ac_holder_1 = models.CharField(max_length=50, null=True, blank=True)
    bank_ac_no_1 = models.CharField(max_length=35, null=True, blank=True)
    bank_id_2 = models.IntegerField(null=True, blank=True)
    bank_name_2 = models.CharField(max_length=60, null=True, blank=True)
    bank_br_id_2 = models.IntegerField(null=True, blank=True)
    bank_br_name_2 = models.CharField(max_length=100, null=True, blank=True)
    swift_id_2 = models.CharField(max_length=12, null=True, blank=True)
    ifsc_code_2 = models.CharField(max_length=12, null=True, blank=True)
    iban_cpf_no_2 = models.CharField(max_length=30, null=True, blank=True)
    correspondent_bank_2 = models.CharField(max_length=75, null=True, blank=True)
    intermediary_id_2 = models.CharField(max_length=12, null=True, blank=True)
    sort_code_2 = models.CharField(max_length=8, null=True, blank=True)
    bank_ac_holder_2 = models.CharField(max_length=50, null=True, blank=True)
    bank_ac_no_2 = models.CharField(max_length=35, null=True, blank=True)
    pan_dms_path = models.CharField(max_length=75, null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_official_info"



class FsOtherDtl(models.Model):
    """Boiler suit and safety shoe size (legacy Fs_Other_Dtl)."""

    fs_emp = models.OneToOneField("core.MstFsEmployee", db_column="fs_emp_id", primary_key=True, on_delete=models.CASCADE, related_name="+")
    boiler_suit_size = models.CharField(max_length=4)
    safety_shoes_size = models.IntegerField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()

    class Meta:
        db_table = "hr_fs_other_dtl"



class FsPrvRigEx(models.Model):
    """Previous rig experience (legacy Fs_Prv_Rig_Ex)."""

    prv_rig_ex_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    rig_company_name = models.CharField(max_length=50)
    rank = models.ForeignKey("core.MstRank", db_column="rank_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey("core.MstRig", db_column="rig_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    rig_name = models.CharField(max_length=40, null=True, blank=True)
    rig_subtype = models.ForeignKey("core.MstRigSubtype", db_column="rig_subtype_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    rig_location = models.CharField(max_length=25, null=True, blank=True)
    date_format = models.CharField(max_length=1, null=True, blank=True)
    from_dt = models.DateField(null=True, blank=True)
    to_dt = models.DateField(null=True, blank=True)
    exp_years = models.IntegerField(null=True, blank=True)
    exp_months = models.IntegerField(null=True, blank=True)
    display_order = models.IntegerField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_prv_rig_ex"



class FsQualification(models.Model):
    """Qualifications of an employee (legacy Fs_Qualification)."""

    fs_qualification_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    qualification = models.ForeignKey("core.MstQualification", db_column="qualification_id", on_delete=models.PROTECT, related_name="+")
    completion_year = models.CharField(max_length=4, null=True, blank=True)
    institute_name = models.CharField(max_length=50, null=True, blank=True)
    location = models.ForeignKey("core.MstLocation", db_column="location_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    remarks = models.CharField(max_length=50, null=True, blank=True)
    marks_obtained = models.CharField(max_length=10, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_qualification"



class FsRelationDtl(models.Model):
    """Family members of an employee (legacy Fs_Relation_Dtl)."""

    fs_relation_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    fs_relation_name = models.CharField(max_length=30)
    relation = models.ForeignKey("core.MstRelationDtl", db_column="relation_id", on_delete=models.PROTECT, related_name="+")
    gender = models.CharField(max_length=1, null=True, blank=True)
    fs_rel_dob = models.DateField(null=True, blank=True)
    fs_rel_pob = models.CharField(max_length=20, null=True, blank=True)
    fs_rel_country = models.ForeignKey("core.MstCountry", db_column="fs_rel_country_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    fs_rel_pp_no = models.CharField(max_length=15, null=True, blank=True)
    fs_rel_pp_dt = models.DateField(null=True, blank=True)
    fs_rel_pp_country = models.ForeignKey("core.MstCountry", db_column="fs_rel_pp_country_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    fs_rel_pp_place = models.ForeignKey("core.MstLocation", db_column="fs_rel_pp_place_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    fs_rel_pp_valid_till = models.DateField(null=True, blank=True)
    fs_rel_pp_ecnr = models.CharField(max_length=1)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_relation_dtl"



class FsVisa(models.Model):
    """Visas of an employee (legacy Fs_Visa)."""

    fs_visa_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    country = models.ForeignKey("core.MstCountry", db_column="country_id", on_delete=models.PROTECT, related_name="+")
    fs_visa_no = models.CharField(max_length=15)
    fs_visa_dt = models.DateField()
    fs_visa_valid_till = models.DateField()
    location = models.ForeignKey("core.MstLocation", db_column="location_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    location_other = models.CharField(max_length=50, null=True, blank=True)  # a place typed in when it is not in the Location list
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_visa"



class FsEmpExitDtl(models.Model):
    """Why an employee left (legacy Fs_Emp_Exit_Dtl): one row per leaver. Feeds the Employee Dashboard's Exit Analysis."""

    fs_emp = models.OneToOneField("core.MstFsEmployee", db_column="fs_emp_id", primary_key=True, on_delete=models.PROTECT, related_name="+")
    leaving_reason = models.ForeignKey("core.MstLeavingReason", db_column="leaving_reason_id", on_delete=models.PROTECT, related_name="+")
    leaving_reason_dtl = models.ForeignKey("core.MstLeavingReasonDtl", db_column="leaving_reason_dtl_id", on_delete=models.PROTECT, related_name="+")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()

    class Meta:
        db_table = "hr_fs_emp_exit_dtl"


class MstFsKinDtl(models.Model):
    """Next of kin of an employee (legacy Mst_Fs_Kin_Dtl)."""

    fs_kin_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    fs_kin_name = models.CharField(max_length=30)
    relation = models.ForeignKey("core.MstRelationDtl", db_column="relation_id", on_delete=models.PROTECT, related_name="+")
    fs_kin_addr = models.CharField(max_length=100)
    fs_kin_tele = models.CharField(max_length=30)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_mst_fs_kin_dtl"



class FsCertificates(models.Model):
    """Certificates held by an employee (legacy Fs_Certificates)."""

    fs_certificate_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    cert = models.ForeignKey("core.MstCert", db_column="cert_id", on_delete=models.PROTECT, related_name="+")
    cert_level = models.CharField(max_length=40, null=True, blank=True)
    fs_cert_no = models.CharField(max_length=30, null=True, blank=True)
    fs_cert_dt = models.DateField(null=True, blank=True)
    location = models.ForeignKey("core.MstLocation", db_column="location_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    institute = models.ForeignKey("core.MstCertInstitute", db_column="cert_institute_id", on_delete=models.PROTECT, related_name="+", null=True, blank=True)
    cert_institute = models.CharField(max_length=100, null=True, blank=True)
    fs_cert_valid_till = models.DateField(null=True, blank=True)
    fs_cert_path = models.CharField(max_length=50)  # "fs_certificates/<id>_<n>.<ext>" once a file is stored; legacy text ("N/Images/...") until its file is migrated or when there is none
    fs_cert_file_stale = models.CharField(max_length=1, default="N")  # Y: the valid-till changed after the file was stored, so the file is out of date and needs replacing
    fs_cert_active = models.CharField(max_length=1)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_fs_certificates"



class KeyPersonnelSchedule(models.Model):
    """One on-rig period (on sign to off sign) of a key person on a rig. NEW table, not in legacy: the key personnel schedules were kept in Excel
    (EE01 Key Personnel Schedule, the Senior Crew sheet of EE-05): each person has a schedule of his own (21 days on and 21 off, some longer) that
    does not follow the crew group rotation. The designation is the title as the sheet shows it (Toolpusher, Night Toolpusher, ...)."""

    key_personnel_schedule_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey("core.MstRig", db_column="rig_id", on_delete=models.PROTECT, related_name="+")
    designation = models.CharField(max_length=60)
    on_dt = models.DateField()
    off_dt = models.DateField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_key_personnel_schedule"
        indexes = [models.Index(fields=["rig", "on_dt"], name="hr_kps_rig_on")]


class EmailNotificationLetter(models.Model):
    """An Email Notification Letter: a letter HR writes to an employee on a rig, printed as a PDF on the rig's company letterhead and mailed to the employee's
    personal address (legacy eos.Email_Notification_Letter). The rig and rank are those of the employee on the day the letter was first saved. Sent date and sender
    are set when the mail goes out."""

    en_letter_id = models.AutoField(primary_key=True)
    fs_emp = models.ForeignKey("core.MstFsEmployee", db_column="fs_emp_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey("core.MstRig", db_column="rig_id", on_delete=models.PROTECT, related_name="+")
    rank = models.ForeignKey("core.MstRank", db_column="rank_id", on_delete=models.PROTECT, related_name="+")
    en_letter_dt = models.DateField()
    en_type = models.ForeignKey("core.MstEmailNotificationType", db_column="en_type_id", on_delete=models.PROTECT, related_name="+")
    en_type_subject = models.CharField(max_length=100)
    en_type_description = models.TextField()
    email_sent_dt = models.DateTimeField(null=True, blank=True)
    email_sent_by_user_id = models.IntegerField(null=True, blank=True)
    changed_after_sent = models.BooleanField(default=False)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hr_email_notification_letter"
