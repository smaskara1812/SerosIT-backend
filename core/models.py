from django.db import models

from .fields import PortableJSONField


class MstDepartment(models.Model):
    """Straight copy of the legacy Mst_Department table structure."""

    dept_id = models.AutoField(primary_key=True)
    dept_name = models.CharField(max_length=50)
    dept_dispname = models.CharField(max_length=25)
    dept_abrv = models.CharField(max_length=8)
    dept_order = models.IntegerField(default=0)
    dept_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_department"
        ordering = ["dept_order"]

    def __str__(self):
        return self.dept_dispname


# ── General masters ──────────────────────────────────────────────────────
# Legacy's "General" master group (masters_registry.py) — straight copies of
# the eos_Mst_* structure, eos_ prefix dropped (same call as cb_ → sys_).
# Cross-group references (Location_Id, Country_Id, Fs_Emp_Id, Rig_Subtype_Id,
# Rig_Type_Id) stay plain nullable ints until those masters exist, same
# pattern as dept_id before Mst_Department was built.


class MstCostCentreType(models.Model):
    cost_centre_type_id = models.AutoField(primary_key=True)
    cost_centre_type_name = models.CharField(max_length=15)
    cost_centre_type_shortname = models.CharField(max_length=10)
    cost_centre_type_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_cost_centre_type"

    def __str__(self):
        return self.cost_centre_type_name


class MstContractor(models.Model):
    contractor_id = models.AutoField(primary_key=True)
    contractor_name = models.CharField(max_length=40)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_contractor"

    def __str__(self):
        return self.contractor_name


class MstCertInstitute(models.Model):
    cert_institute_id = models.AutoField(primary_key=True)
    cert_institute_name = models.CharField(max_length=100)
    cert_institute_shortname = models.CharField(max_length=10)
    cert_institute_address = models.CharField(max_length=100, null=True, blank=True)
    location = models.ForeignKey(
        "MstLocation",
        db_column="location_id",
        on_delete=models.PROTECT,
        related_name="cert_institutes",
    )
    tel_no = models.CharField(max_length=15, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_cert_institute"

    def __str__(self):
        return self.cert_institute_name


class MstBussCertIssueAuthority(models.Model):
    """Straight copy of legacy Mst_Buss_Cert_Issue_Authority — who issued a
    business certificate (classification society, flag state authority,
    etc.)."""

    buss_cert_issue_auth_id = models.AutoField(primary_key=True)
    buss_cert_issue_authority = models.CharField(max_length=75)
    buss_cert_issue_abrv = models.CharField(max_length=7)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_buss_cert_issue_authority"

    def __str__(self):
        return self.buss_cert_issue_authority


class MstBussCertType(models.Model):
    """Straight copy of legacy Mst_Buss_Cert_Type — Mandatory / Non
    Mandatory / Others classification for a business certificate."""

    buss_cert_type_id = models.AutoField(primary_key=True)
    buss_cert_type = models.CharField(max_length=15)
    buss_cert_type_abrv = models.CharField(max_length=5)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_buss_cert_type"

    def __str__(self):
        return self.buss_cert_type


class MstBussCert(models.Model):
    """Straight copy of legacy Mst_Buss_Cert — a business certificate
    (IAPP, Certificate of Class, etc.), its type and default validity
    period.

    The Business_System_Id_N columns are checkboxes in the legacy "Extended
    to" section, fixed to seven rows of the legacy Mst_Business_System
    master (2=Shipping, 5=Dredging, 6=Oilfield Services, 7=Logistics,
    8=Oil Terminal, 9=Bulk Terminal, 11=Offshore Sub Sea) — checked stores
    that business system's own id, unchecked is NULL. Kept as that exact
    shape for a faithful copy rather than a join to a system-picker table
    (Mst_Business_System itself isn't part of this app)."""

    buss_cert_id = models.AutoField(primary_key=True)
    buss_cert_name = models.CharField(max_length=90)
    buss_cert_type = models.ForeignKey(
        MstBussCertType,
        db_column="buss_cert_type_id",
        on_delete=models.PROTECT,
        related_name="certificates",
    )
    buss_cert_validity = models.CharField(max_length=15)
    business_system_id_2 = models.IntegerField(null=True, blank=True)  # Shipping
    business_system_id_5 = models.IntegerField(null=True, blank=True)  # Dredging
    business_system_id_6 = models.IntegerField(null=True, blank=True)  # Oilfield Services
    business_system_id_7 = models.IntegerField(null=True, blank=True)  # Logistics
    business_system_id_8 = models.IntegerField(null=True, blank=True)  # Oil Terminal
    business_system_id_9 = models.IntegerField(null=True, blank=True)  # Bulk Terminal
    business_system_id_11 = models.IntegerField(null=True, blank=True)  # Offshore Sub Sea
    buss_cert_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_buss_cert"

    def __str__(self):
        return self.buss_cert_name


class MstCertType(models.Model):
    """Straight copy of legacy Mst_Cert_Type — classification for a
    Certificate (Mst_Cert), distinct from Mst_Buss_Cert_Type (which
    classifies business certificates like IAPP, not personal/crew
    certificates)."""

    cert_type_id = models.AutoField(primary_key=True)
    cert_type_name = models.CharField(max_length=40)
    cert_type_abrv = models.CharField(max_length=5)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_cert_type"

    def __str__(self):
        return self.cert_type_name


class MstCert(models.Model):
    """Straight copy of legacy Mst_Cert — a personal/crew certificate
    (distinct from Mst_Buss_Cert's business certificates).

    Only two of the legacy "Extended to" flags exist on this master
    (Business_System_Id_2=Shipping, Business_System_Id_6=Oilfield
    Services) — unlike Mst_Fs_Category/Mst_Rank's four, this table's
    legacy form only ever showed these two."""

    cert_id = models.AutoField(primary_key=True)
    cert_name = models.CharField(max_length=80)
    cert_abrv = models.CharField(max_length=12)
    cert_type = models.ForeignKey(
        MstCertType,
        db_column="cert_type_id",
        on_delete=models.PROTECT,
        related_name="certs",
    )
    vessel_dept = models.ForeignKey(
        "MstVesselDept",
        db_column="vessel_dept_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="certs",
    )
    # Legacy free code, not shown on the legacy form itself (real values are
    # NULL/'E'/'I' — meaning undocumented). Kept for a faithful copy, same
    # treatment as MstFsCategory's business_system_id_16.
    cert_training_type = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)  # Shipping
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)  # Oilfield Services
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_cert"

    def __str__(self):
        return self.cert_name


class MstQualification(models.Model):
    """Straight copy of legacy Mst_Qualification — an academic or
    professional qualification. Same two-flag "Extended to" shape as
    Mst_Cert (Shipping/Oilfield Services only)."""

    QUALIFICATION_TYPE_CHOICES = [
        ("A", "Academic"),
        ("P", "Professional"),
    ]

    qualification_id = models.AutoField(primary_key=True)
    qualification_name = models.CharField(max_length=50)
    qualification_abrv = models.CharField(max_length=10)
    qualification_type = models.CharField(max_length=1, choices=QUALIFICATION_TYPE_CHOICES)
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)  # Shipping
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)  # Oilfield Services
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_qualification"

    def __str__(self):
        return self.qualification_name


class MstRelationDtl(models.Model):
    """Straight copy of legacy Mst_Relation_Dtl — a next-of-kin/family
    relation (Mother, Father, Wife, ...)."""

    relation_id = models.AutoField(primary_key=True)
    relation = models.CharField(max_length=30)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_relation_dtl"

    def __str__(self):
        return self.relation


class MstLeavingReason(models.Model):
    """Straight copy of legacy Mst_Leaving_Reason — top-level reason an
    employee left (Resigned, Retired, Terminated, ...)."""

    leaving_reason_id = models.AutoField(primary_key=True)
    leaving_reason = models.CharField(max_length=40)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_leaving_reason"

    def __str__(self):
        return self.leaving_reason


class MstLeavingReasonDtl(models.Model):
    """Straight copy of legacy Mst_Leaving_Reason_Dtl — a finer-grained
    detail under one Leaving Reason (e.g. Terminated -> Incompetency)."""

    leaving_reason_dtl_id = models.AutoField(primary_key=True)
    leaving_reason = models.ForeignKey(
        MstLeavingReason, db_column="leaving_reason_id", on_delete=models.PROTECT, related_name="details"
    )
    leaving_reason_dtl = models.CharField(max_length=40)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_leaving_reason_dtl"

    def __str__(self):
        return self.leaving_reason_dtl


class MstBusinessSystem(models.Model):
    """Straight copy of legacy Mst_Business_System — the 17 business-unit
    rows whose ids are the same ones already used everywhere else in this
    app as the business_system_id_N "Extended to" flag columns (2=Shipping,
    5=Dredging, 6=Oilfield Services, 11=Offshore Sub Sea, etc.). Carries
    each unit's own outbound-mail account, including a plaintext password —
    already stored that way in the legacy source; kept as a faithful copy,
    not a new exposure."""

    business_system_id = models.AutoField(primary_key=True)
    buss_system_dtl = models.CharField(max_length=30)
    buss_system_abrv = models.CharField(max_length=6)
    buss_system_schema_name = models.CharField(max_length=6)
    mail_from_address = models.CharField(max_length=30, null=True, blank=True)
    mail_user_name = models.CharField(max_length=30, null=True, blank=True)
    mail_user_password = models.CharField(max_length=500, null=True, blank=True)  # encrypted (core/secret_box.py), never returned by the API
    owner_name = models.CharField(max_length=100, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_business_system"

    def __str__(self):
        return self.buss_system_dtl


class MailAlertDtl(models.Model):
    """Straight copy of legacy Mail_Alert_Dtl — an automated mail alert
    definition (what triggers it, how often, what it says). Business_System
    and Menu are deliberately dropped: Business_System_Id isn't carried over
    at all (by request), and Menu_Id pointed at legacy's separate 528-row
    Mst_Menu navigation tree, unrelated to this app's own sys_menu and with
    no use here."""

    ALERT_TYPE_CHOICES = [
        ("S", "Scheduled"),
        ("E", "Event"),
        ("U", "User-based"),
    ]
    ALERT_CATEGORY_CHOICES = [
        ("A", "Alert"),
        ("R", "Report"),
        ("M", "MIS"),
        ("S", "Message"),
    ]

    alert_id = models.AutoField(primary_key=True)
    alert_type = models.CharField(max_length=1, choices=ALERT_TYPE_CHOICES)
    alert_category = models.CharField(max_length=1, choices=ALERT_CATEGORY_CHOICES)
    alert_name = models.CharField(max_length=60)
    alert_window = models.IntegerField()
    alert_freq = models.IntegerField()
    mail_subject = models.CharField(max_length=60)
    particulars = models.CharField(max_length=125)
    next_mail_dt = models.DateTimeField(null=True, blank=True)
    start_time = models.IntegerField()
    # Checked stores 'Y', unchecked is NULL — same "Extended to"-style flag
    # shape used everywhere else, not this table's own invention.
    additional_alert = models.CharField(max_length=1, null=True, blank=True)
    # Legacy free text, not shown on the legacy form itself.
    alert_display_name = models.CharField(max_length=125, null=True, blank=True)
    alert_active = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mail_alert_dtl"

    def __str__(self):
        return self.alert_name


class MailAlertToUser(models.Model):
    """Straight copy of legacy Mail_Alert_To_User — one recipient on one
    Alert's distribution list."""

    ADDRESSEE_TYPE_CHOICES = [
        ("T", "To"),
        ("C", "Cc"),
        ("B", "Bcc"),
    ]

    mail_alert_to_user_id = models.AutoField(primary_key=True)
    alert = models.ForeignKey(
        MailAlertDtl, db_column="alert_id", on_delete=models.PROTECT, related_name="recipients"
    )
    # The recipient as a user (nullable: someone who is not a user is added by name and email only). The email is stored on the row too,
    # copied from the user and editable.
    user = models.ForeignKey(
        "MstUser", db_column="user_id", null=True, blank=True, on_delete=models.PROTECT, related_name="mail_alerts"
    )
    recipient_name = models.CharField(max_length=100, null=True, blank=True)
    email_addr = models.CharField(max_length=45)
    # Checked stores 'Y', unchecked is NULL/blank.
    read_receipt = models.CharField(max_length=1, null=True, blank=True)
    mail_alert_from = models.DateField()
    # Legacy free field, not shown on the legacy form.
    mail_alert_to = models.DateField(null=True, blank=True)
    addressee_type = models.CharField(max_length=1, choices=ADDRESSEE_TYPE_CHOICES)
    mail_alert_order = models.IntegerField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mail_alert_to_user"

    def __str__(self):
        return f"{self.alert.alert_name} — {self.email_addr}"


class MstEmailNotificationType(models.Model):
    en_type_id = models.AutoField(primary_key=True)
    en_type_name = models.CharField(max_length=50)
    en_type_subject = models.CharField(max_length=100)
    en_description = models.TextField()
    en_type_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_email_notification_type"

    def __str__(self):
        return self.en_type_name


class MstOperator(models.Model):
    operator_id = models.AutoField(primary_key=True)
    operator_name = models.CharField(max_length=60)
    operator_short_name = models.CharField(max_length=15)
    operator_sap_code = models.CharField(max_length=8, null=True, blank=True)
    wbs_client_code = models.CharField(max_length=4, null=True, blank=True)
    location = models.ForeignKey(
        "MstLocation",
        db_column="location_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="operators",
    )
    country = models.ForeignKey(
        "MstCountry",
        db_column="country_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="operators",
    )
    contact_person = models.CharField(max_length=75, null=True, blank=True)
    tel_no = models.CharField(max_length=12, null=True, blank=True)
    email_id = models.EmailField(max_length=40, null=True, blank=True)
    operator_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_operator"

    def __str__(self):
        return self.operator_name


class MstRigType(models.Model):
    rig_type_id = models.AutoField(primary_key=True)
    rig_type_name = models.CharField(max_length=15)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_rig_type"

    def __str__(self):
        return self.rig_type_name


class MstRigSubtype(models.Model):
    rig_subtype_id = models.AutoField(primary_key=True)
    rig_subtype_name = models.CharField(max_length=20)
    rig_type = models.ForeignKey(
        MstRigType, db_column="rig_type_id", on_delete=models.PROTECT, related_name="subtypes"
    )
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_rig_subtype"

    def __str__(self):
        return self.rig_subtype_name


class MstRig(models.Model):
    rig_id = models.AutoField(primary_key=True)
    rig_name = models.CharField(max_length=40)
    rig_short_name = models.CharField(max_length=8)
    old_rig_name = models.CharField(max_length=40, null=True, blank=True)
    rig_subtype = models.ForeignKey(
        MstRigSubtype, db_column="rig_subtype_id", on_delete=models.PROTECT, related_name="rigs"
    )
    rig_type = models.ForeignKey(
        MstRigType, db_column="rig_type_id", on_delete=models.PROTECT, related_name="rigs"
    )
    rig_built_dt = models.DateField()
    rig_tel_no = models.CharField(max_length=25, null=True, blank=True)
    rig_fax_no = models.CharField(max_length=15, null=True, blank=True)
    rig_email_id = models.EmailField(max_length=50, null=True, blank=True)
    personnel_area = models.CharField(max_length=10, null=True, blank=True)
    org_unit_code = models.CharField(max_length=10, null=True, blank=True)
    rig_from = models.DateField()
    rig_to = models.DateField(null=True, blank=True)
    rig_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_rig"

    def __str__(self):
        return self.rig_name


class MstCostCentre(models.Model):
    cost_centre_id = models.AutoField(primary_key=True)
    cost_centre_type = models.ForeignKey(
        MstCostCentreType,
        db_column="cost_centre_type_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="cost_centres",
    )
    cost_centre_name = models.CharField(max_length=50)
    old_cost_centre_name = models.CharField(max_length=50, null=True, blank=True)
    rig = models.ForeignKey(
        MstRig,
        db_column="rig_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="cost_centres",
    )
    fs_emp = models.ForeignKey(
        "MstFsEmployee",
        db_column="fs_emp_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="cost_centres",
    )
    location = models.ForeignKey(
        "MstLocation",
        db_column="location_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="cost_centres",
    )
    cost_centre_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_cost_centre"

    def __str__(self):
        return self.cost_centre_name


# ── HR masters ───────────────────────────────────────────────────────────
# Legacy's "HR" master group. Travel Eligibility / Reporting Structure are
# still deferred — they're FK-combination rows with no name field of their
# own, and now that Fs_Category/Rank exist, building them for real is a
# reasonable next step. Job Descriptions (header+detail) needs its own UI,
# not this file's generic single-table shape — deferred separately.


class MstCompetency(models.Model):
    competency_id = models.AutoField(primary_key=True)
    competency_name = models.CharField(max_length=50)
    department = models.ForeignKey(
        MstDepartment,
        db_column="dept_id",
        on_delete=models.PROTECT,
        related_name="competencies",
    )
    active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_competency"

    def __str__(self):
        return self.competency_name


class MstEdType(models.Model):
    """Earning or Deduction (legacy eos.Mst_ED_Type, 2 rows)."""

    ed_type_id = models.AutoField(primary_key=True)
    ed_type_name = models.CharField(max_length=20)
    ed_type_abrv = models.CharField(max_length=5, blank=True, default="")
    cr_user_id = models.IntegerField(null=True, blank=True)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_ed_type"

    def __str__(self):
        return self.ed_type_name


class MstMitc(models.Model):
    """Most Important Terms and Conditions an applicant accepts with the offer letter (new, no legacy table). One row per version of the wording; mitc_points holds
    one clause per line. Exactly one row is active: the one a new signing link takes a copy of. Every acceptance keeps its own copy (version and exact text), so
    changing or deleting a row here never changes what an applicant already accepted."""

    mitc_id = models.AutoField(primary_key=True)
    mitc_version = models.CharField(max_length=30)
    mitc_points = models.TextField()
    mitc_active = models.CharField(max_length=1, null=True, blank=True, default="N")
    cr_user_id = models.IntegerField(null=True, blank=True)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_mitc"

    def __str__(self):
        return self.mitc_version


class MstAreaOfInterest(models.Model):
    """The areas of interest an applicant or employee can pick (new table; the legacy form had the ten names fixed in the page). The applicant and the employee keep the
    NAME (varchar 15, as in the legacy column), so the two columns need no change and the 2,900 rows already holding a name stay valid."""

    area_of_interest_id = models.AutoField(primary_key=True)
    area_of_interest_name = models.CharField(max_length=15)
    area_of_interest_active = models.CharField(max_length=1, null=True, blank=True, default="Y")
    cr_user_id = models.IntegerField(null=True, blank=True)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_area_of_interest"

    def __str__(self):
        return self.area_of_interest_name


class MstEd(models.Model):
    """Earnings and Deductions: the pay components (legacy eos.Mst_ED, 35 rows: Basic, HRA, PF, Washing Allowance ...). The Offer Letter keeps one row per
    component (hr.FsOfferLetterComponent) instead of one column each, so adding a component here needs no table change. The ids are the legacy ED_Id values.
    Legacy flags carried as they were (blank = no): taxable, perquisite, pattern. Two columns are new: in_offer_letter (the component can be put on an offer
    letter) and counts_in_total (by default its amount counts toward the letter's total salary). The legacy payroll dependency flags (Serv_Dtl_DpnDt,
    Artcl_Prd_DpnDt_Old, Ship_DpnDt, Slab_DpnDt, Formula_DpnDt) are not carried: only the payroll engine reads them."""

    ed_id = models.AutoField(primary_key=True)
    ed_type = models.ForeignKey(MstEdType, db_column="ed_type_id", on_delete=models.PROTECT, related_name="eds")
    ed_name = models.CharField(max_length=50)
    ed_abrv = models.CharField(max_length=15, blank=True, default="")
    pattern = models.CharField(max_length=1, null=True, blank=True)
    taxable = models.CharField(max_length=1, null=True, blank=True)
    perquisite = models.CharField(max_length=1, null=True, blank=True)
    ed_order = models.SmallIntegerField(default=0)
    ed_active = models.CharField(max_length=1, null=True, blank=True, default="Y")  # a new component starts active; legacy blank = inactive
    in_offer_letter = models.CharField(max_length=1, null=True, blank=True)
    counts_in_total = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField(null=True, blank=True)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_ed"

    def __str__(self):
        return self.ed_name


class MstFsCategory(models.Model):
    """Employee category (Officer/Petty Officer/Crew/etc). The
    Business_System_Id_* flags are legacy cross-system integration toggles —
    kept in the schema for a faithful copy, not surfaced in the edit form."""

    fs_category_id = models.AutoField(primary_key=True)
    fs_category_name = models.CharField(max_length=25)
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_5 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_11 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_16 = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_fs_category"

    def __str__(self):
        return self.fs_category_name


class MstVesselDept(models.Model):
    vessel_dept_id = models.AutoField(primary_key=True)
    vessel_dept_name = models.CharField(max_length=25)
    vessel_dept_order = models.IntegerField(default=0)
    # Same "Extended to" shape as MstFsCategory/MstRank — checked stores
    # 'Y', unchecked is NULL. Only Business_System_Id_6 (Oilfield Services)
    # is surfaced on the form; the other three stay as whatever's in the DB.
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_5 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_11 = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_vessel_dept"

    def __str__(self):
        return self.vessel_dept_name


class MstRank(models.Model):
    rank_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory,
        db_column="fs_category_id",
        on_delete=models.PROTECT,
        related_name="ranks",
    )
    vessel_dept = models.ForeignKey(
        MstVesselDept,
        db_column="vessel_dept_id",
        on_delete=models.PROTECT,
        related_name="ranks",
    )
    rank_name = models.CharField(max_length=35)
    rank_abrv = models.CharField(max_length=7)
    rank_order = models.IntegerField(default=0)
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_5 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_11 = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_rank"
        ordering = ["rank_order"]

    def __str__(self):
        return self.rank_name


class JobDescriptionHdr(models.Model):
    """
    A named section (e.g. "Position Summary", "Essential Job Functions")
    within a Rank's job description. Each section holds one or more detail
    lines (JobDescriptionDtl) — this is a real header+detail structure, not
    a flat lookup, so it gets its own editor UI rather than the generic
    single-table masters page.
    """

    jd_hdr_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT
    )
    rank = models.ForeignKey(
        MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="jd_headers"
    )
    jd_hdr_description = models.CharField(max_length=75)
    jd_hdr_order = models.IntegerField(default=0)
    jd_hdr_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "job_description_hdr"
        ordering = ["jd_hdr_order"]

    def __str__(self):
        return self.jd_hdr_description


class JobDescriptionDtl(models.Model):
    jd_dtl_id = models.AutoField(primary_key=True)
    header = models.ForeignKey(
        JobDescriptionHdr, db_column="jd_hdr_id", on_delete=models.CASCADE, related_name="details"
    )
    jd_dtl_description = models.CharField(max_length=500)
    jd_dtl_order = models.IntegerField(default=0)
    jd_dtl_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "job_description_dtl"
        ordering = ["jd_dtl_order"]

    def __str__(self):
        return self.jd_dtl_description[:50]


TRAVEL_MODE_CHOICES = [("A", "Air"), ("R", "Rail"), ("C", "Coach")]


class TravelEligibility(models.Model):
    """
    An FK-combination row (Category + Rank + travel mode → entitled class),
    no name field of its own — legacy's own audit code notes this. The
    serializer synthesizes a display label from rank + mode for the UI.
    """

    travel_eligibility_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT
    )
    rank = models.ForeignKey(MstRank, db_column="rank_id", on_delete=models.PROTECT)
    travel_mode = models.CharField(max_length=1, choices=TRAVEL_MODE_CHOICES)
    travel_class = models.CharField(max_length=225)
    travel_preference = models.IntegerField(default=1)
    eligible_from = models.DateField()
    eligible_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "travel_eligibility"

    def __str__(self):
        return f"{self.rank.rank_name} — {self.get_travel_mode_display()}"


class ReportingStructure(models.Model):
    """Who reports to whom, by rank (Category + Rank → Reporting Rank). No
    name field of its own — same FK-combo shape as TravelEligibility."""

    reporting_structure_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT
    )
    rank = models.ForeignKey(
        MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="+"
    )
    reporting_rank = models.ForeignKey(
        MstRank,
        db_column="reporting_rank_id",
        on_delete=models.PROTECT,
        related_name="+",
        null=True,
        blank=True,
    )
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "reporting_structure"

    def __str__(self):
        if self.reporting_rank_id:
            return f"{self.rank.rank_name} → {self.reporting_rank.rank_name}"
        return f"{self.rank.rank_name} (top of chain)"


class MstRigOperation(models.Model):
    rig_operation_id = models.AutoField(primary_key=True)
    rig_operation_name = models.CharField(max_length=65)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_rig_operation"

    def __str__(self):
        return self.rig_operation_name


class MstContactExposureType(models.Model):
    contact_expo_type_id = models.AutoField(primary_key=True)
    contact_expo_type_name = models.CharField(max_length=65)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_contact_exposure_type"

    def __str__(self):
        return self.contact_expo_type_name


INDICATOR_REPORT_TYPE_CHOICES = [("Leading", "Leading"), ("Lagging", "Lagging")]


class MstIndicatorType(models.Model):
    """indicator_type_order is a per-Report_Type sequence, auto-assigned on
    create (append-to-end) — never user-editable, matching legacy."""

    indicator_type_id = models.AutoField(primary_key=True)
    indicator_type_name = models.CharField(max_length=65)
    indicator_type_order = models.IntegerField(default=0)
    report_type = models.CharField(max_length=7, choices=INDICATOR_REPORT_TYPE_CHOICES)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_indicator_type"
        ordering = ["report_type", "indicator_type_order"]

    def __str__(self):
        return self.indicator_type_name


class MstIndicatorSubtype(models.Model):
    """indicator_subtype_order is a per-Indicator_Type sequence, same
    auto-assign-on-create pattern as indicator_type_order."""

    indicator_subtype_id = models.AutoField(primary_key=True)
    indicator_type = models.ForeignKey(
        MstIndicatorType, db_column="indicator_type_id", on_delete=models.PROTECT, related_name="subtypes"
    )
    indicator_subtype_name = models.CharField(max_length=65)
    indicator_subtype_order = models.IntegerField(default=0)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_indicator_subtype"
        ordering = ["indicator_type__indicator_type_name", "indicator_subtype_order"]

    def __str__(self):
        return self.indicator_subtype_name


class MstPartsOfBody(models.Model):
    part_of_body_id = models.AutoField(primary_key=True)
    part_of_body_name = models.CharField(max_length=60)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_parts_of_body"

    def __str__(self):
        return self.part_of_body_name


class MstQhseCategory(models.Model):
    qhse_category_id = models.AutoField(primary_key=True)
    qhse_category_name = models.CharField(max_length=100)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_qhse_category"

    def __str__(self):
        return self.qhse_category_name


HSE_ACTIVITY_TYPE_CHOICES = [
    ("IN", "Inspection"),
    ("DR", "Drill"),
    ("AU", "Audit"),
    ("OT", "Other"),
]


class MstHseActivity(models.Model):
    hse_activity_id = models.AutoField(primary_key=True)
    hse_activity_name = models.CharField(max_length=50)
    hse_activity_type = models.CharField(max_length=2, choices=HSE_ACTIVITY_TYPE_CHOICES)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_hse_activity"

    def __str__(self):
        return self.hse_activity_name


class MstHseConsumable(models.Model):
    hse_consumable_id = models.AutoField(primary_key=True)
    hse_consumable_name = models.CharField(max_length=100)
    hse_consumption_unit = models.CharField(max_length=15)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_hse_consumable"

    def __str__(self):
        return self.hse_consumable_name


HSE_MANHOURS_PARTY_TYPE_CHOICES = [
    ("SEROS", "SEROS"),
    ("TP", "Third Party"),
]


class MstHseManhoursParty(models.Model):
    """MIS Monthly HSE Return → Manhours tab's row source. cost_centre_type
    scopes a row to Rig/Base-Yard/Office cost centres (null = applies to
    all types), matching legacy's per-cost-centre-type party list."""

    hse_manhours_party_id = models.AutoField(primary_key=True)
    hse_manhours_party_name = models.CharField(max_length=50)
    hse_manhours_party_type = models.CharField(max_length=5, choices=HSE_MANHOURS_PARTY_TYPE_CHOICES)
    cost_centre_type = models.ForeignKey(
        MstCostCentreType,
        db_column="cost_centre_type_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="hse_manhours_parties",
    )
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_hse_manhours_party"

    def __str__(self):
        return self.hse_manhours_party_name


class MstHseMeeting(models.Model):
    hse_meeting_id = models.AutoField(primary_key=True)
    hse_meeting_type = models.CharField(max_length=50)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_hse_meeting"

    def __str__(self):
        return self.hse_meeting_type


HAZ_TYPE_CLASS_CHOICES = [("Positive", "Positive"), ("Negative", "Negative")]


class MstHazardType(models.Model):
    """haz_type_active is always 'Y' in legacy — hardcoded on create there,
    never exposed for editing — so it's kept but not surfaced in the form."""

    haz_type_id = models.AutoField(primary_key=True)
    haz_type_name = models.CharField(max_length=25)
    haz_type_class = models.CharField(max_length=8, choices=HAZ_TYPE_CLASS_CHOICES)
    haz_type_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_hazard_type"

    def __str__(self):
        return self.haz_type_name


class MstWorkingDesignation(models.Model):
    """Straight copy of legacy Mst_Working_Designation (a person's job title, ~240 rows). Used by the user's person details."""

    working_designation_id = models.AutoField(primary_key=True)
    working_designation = models.CharField(max_length=40)
    critical_flag = models.CharField(max_length=1, default="N")
    usage_filter = models.CharField(max_length=3, null=True, blank=True)
    working_designation_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField(default=0)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_working_designation"

    def __str__(self):
        return self.working_designation


class MstUser(models.Model):
    """
    Straight copy of the legacy Mst_User table structure (smallint columns
    widened to IntegerField — no other landmines known yet).

    user_id keeps a real AutoField as its PK (not a hand-rolled MAX(id)+1)
    so it behaves correctly going forward; the legacy backfill script writes
    the old USER_ID values into it explicitly and reseeds the auto-increment
    counter afterwards, preserving those IDs without losing real auto-increment.
    """

    user_id = models.AutoField(primary_key=True)
    user_name = models.CharField(max_length=60)
    # The legacy employee this user came from: a plain number kept for traceability and for re-imports (no table behind it any more).
    emp_id = models.IntegerField(db_column="emp_id", null=True, blank=True)
    # Mst_NonEmployee lives in legacy's separate hr_ module (visa,
    # deficiency-tracking, etc.) that hasn't been brought over — left as a
    # plain id rather than pulling that whole subsystem in for one FK.
    nonemp_id = models.IntegerField(null=True, blank=True)
    # A real FK now that Mst_Department exists — legacy only had a bare
    # smallint column, but we have "complete control" over the schema here.
    department = models.ForeignKey(
        MstDepartment,
        db_column="dept_id",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="users",
    )
    # NOT unique — the real legacy data has ~17 login_ids duplicated across
    # an active + inactive row each (rehires, name changes), so the app layer
    # (SerosAuthBackend) has to pick the right row, not the DB constraint.
    user_login_id = models.CharField(max_length=20, db_index=True)
    user_active = models.CharField(max_length=1, default="Y")
    user_type_id = models.CharField(max_length=1)
    mac_address = models.CharField(max_length=17, null=True, blank=True)
    user_from = models.DateField()
    user_to = models.DateField(null=True, blank=True)
    user_email = models.EmailField(max_length=40, null=True, blank=True)
    # Person details that used to live only in legacy Mst_Employee (carried here so the app no longer needs that table). user_name,
    # user_login_id, user_email, dept_id and user_from/user_to above already cover the rest of what Mst_Employee held.
    first_name = models.CharField(max_length=26, null=True, blank=True)
    middle_name = models.CharField(max_length=20, null=True, blank=True)
    last_name = models.CharField(max_length=35, null=True, blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    company = models.ForeignKey(
        "MstCompany", db_column="company_id", null=True, blank=True, on_delete=models.PROTECT, related_name="users"
    )
    mobile_no = models.CharField(max_length=16, null=True, blank=True)
    work_designation = models.ForeignKey(
        "MstWorkingDesignation", db_column="work_designation_id", null=True, blank=True, on_delete=models.PROTECT, related_name="users"
    )
    # Stored under MEDIA_ROOT/mst_employee_images/<user id>_<n>.<ext>
    profile_picture_path = models.CharField(max_length=100, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_user"

    def __str__(self):
        return self.user_login_id


class MstUserPassword(models.Model):
    """Local SHA-256 password, same shape as the legacy cb_mst_user_password
    table. A missing row means the user authenticates via AD instead."""

    user = models.OneToOneField(
        MstUser,
        on_delete=models.CASCADE,
        primary_key=True,
        db_column="user_id",
        related_name="password_row",
    )
    password_hash = models.CharField(max_length=255)
    set_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "mst_user_password"

    def __str__(self):
        return f"LocalPwd(user_id={self.user_id})"


class LoginAttempt(models.Model):
    """One sign-in attempt, kept for two days: the login throttle (core/login_guard.py) counts these. `username_key` is the typed name in lower
    case whether or not such a user exists, so an unknown name is throttled exactly like a real one."""

    ts = models.DateTimeField(db_index=True)
    username_key = models.CharField(max_length=60, db_index=True)
    ip = models.CharField(max_length=45, db_index=True)
    device = models.CharField(max_length=36, blank=True, default="")
    success = models.BooleanField(default=False)
    blocked = models.BooleanField(default=False)  # refused by the throttle itself (not counted as a failure)
    nonce = models.CharField(max_length=80, blank=True, default="", db_index=True)  # the one-time number of an encrypted sign-in (used once)

    class Meta:
        db_table = "sys_login_attempt"


class RevokedToken(models.Model):
    """An access token that was signed out before it expired (its `jti`), refused until its own expiry."""

    jti = models.CharField(max_length=64, primary_key=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "sys_revoked_token"


class UserProfile(models.Model):
    """Admin/permission profile for an Mst_User — same shape as the legacy
    cb_user_profile table, renamed off the cb_ (chatbot) prefix since this
    is a system table, not chatbot-specific."""

    user_id = models.IntegerField(primary_key=True)  # Mst_User.user_id
    user_login_id = models.CharField(max_length=20, db_index=True)
    is_app_admin = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sys_user_profile"

    def __str__(self):
        return self.user_login_id


class UserPermission(models.Model):
    """Same shape as legacy cb_user_permissions, renamed to sys_."""

    user_id = models.IntegerField(db_index=True)
    menu_key = models.CharField(max_length=60)
    can_view = models.BooleanField(default=False)
    can_add = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)
    can_export = models.BooleanField(default=False)
    granted_by = models.CharField(max_length=20, blank=True)
    granted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sys_user_permissions"
        unique_together = [("user_id", "menu_key")]

    def __str__(self):
        return f"{self.user_id}:{self.menu_key}"


class UserShortcut(models.Model):
    """One pinned page on a user's Home screen "Shortcuts" tray. Keyed by
    the Django login username (user_login_id), not an MstUser/UserProfile
    id — unlike most of this app's per-user tables, a shortcut is a pure
    personal UI preference with no business meaning, and needs to work even
    for a login (e.g. the Django superuser account) that has no matching
    MstUser/UserProfile row.

    `path` is a frontend route (e.g. "/drilling/drilling-report/new") from
    the nav config — this table only remembers *which* pages are pinned,
    not their label/icon/permission, so renaming or re-permissioning a page
    in nav.js is never out of sync with what's stored here. Whether a
    stored path is still valid or accessible is checked client-side against
    the live nav tree at render time, same as any other nav link."""

    user_shortcut_id = models.AutoField(primary_key=True)
    user_login_id = models.CharField(max_length=20, db_index=True)
    path = models.CharField(max_length=200)
    sort_order = models.IntegerField(default=0)
    cr_dt = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sys_user_shortcut"
        unique_together = [("user_login_id", "path")]
        ordering = ["sort_order", "user_shortcut_id"]

    def __str__(self):
        return f"{self.user_login_id}:{self.path}"


class SysMenu(models.Model):
    """Same shape as legacy cb_menu — drives both the sidebar nav and the
    User Rights permission grid. Renamed off cb_ to sys_."""

    menu_key = models.CharField(max_length=60, unique=True)
    menu_label = models.CharField(max_length=60)
    menu_group = models.CharField(max_length=40, blank=True)
    group_order = models.SmallIntegerField(default=0)
    menu_order = models.SmallIntegerField(default=0)
    view_available = models.BooleanField(default=True)
    add_available = models.BooleanField(default=False)
    edit_available = models.BooleanField(default=False)
    delete_available = models.BooleanField(default=False)
    export_available = models.BooleanField(default=False)
    upload_available = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    # History and revert for this page (see core/audit_revert.py), switched on or off by an App Admin
    # under Admin > History and Revert. One setting for the whole system, not per user. The database
    # default means a menu row inserted by a plain SQL seed starts switched off.
    history_enabled = models.BooleanField(default=False, db_default=False)
    cr_dt = models.DateTimeField(auto_now_add=True)
    mod_dt = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sys_menu"
        ordering = ["group_order", "menu_order"]

    def __str__(self):
        return f"{self.menu_key} ({self.menu_label})"

    def get_actions(self):
        actions = []
        if self.view_available:
            actions.append("view")
        if self.add_available:
            actions.append("add")
        if self.edit_available:
            actions.append("edit")
        if self.delete_available:
            actions.append("delete")
        if self.export_available:
            actions.append("export")
        if self.upload_available:
            actions.append("upload")
        return actions


class SysAuditLog(models.Model):
    """Append-only audit trail — same shape as legacy cb_audit_log, renamed
    to sys_. Never edited/deleted from the app."""

    ts = models.DateTimeField(auto_now_add=True, db_index=True)
    user_id = models.IntegerField(null=True, blank=True, db_index=True)
    username = models.CharField(max_length=50)
    action = models.CharField(max_length=24, db_index=True)
    entity = models.CharField(max_length=60, db_index=True)
    entity_label = models.CharField(max_length=80, blank=True)
    record_id = models.CharField(max_length=40, blank=True)
    record_label = models.CharField(max_length=200, blank=True)
    changes = PortableJSONField(null=True, blank=True)
    ip = models.CharField(max_length=45, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    # Record history / revert (see documents/audit_history_revert_plan.md).
    # target_table + target_pk name the exact row an entry is about (entity is a menu key and
    # record_id a free-text label, neither is reliable enough to revert from). batch_id ties together
    # every entry written by one request. reverted_of points at the entry a revert undid.
    # kind: "change" (a data edit, kept for good) or "event" (export/login/logout, purged after 6 months).
    target_table = models.CharField(max_length=64, blank=True, default="")
    target_pk = models.CharField(max_length=60, blank=True, default="")
    batch_id = models.CharField(max_length=36, blank=True, default="")
    reverted_of = models.BigIntegerField(null=True, blank=True)
    source = models.CharField(max_length=20, blank=True, default="user")
    kind = models.CharField(max_length=10, default="change")
    note = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        db_table = "sys_audit_log"
        ordering = ["-ts"]
        indexes = [
            models.Index(fields=["target_table", "target_pk"], name="audit_target_idx"),
            models.Index(fields=["batch_id"], name="audit_batch_idx"),
            models.Index(fields=["kind", "ts"], name="audit_kind_ts_idx"),
            models.Index(fields=["entity", "ts"]),
            models.Index(fields=["user_id", "ts"]),
            models.Index(fields=["action", "ts"]),
        ]

    def __str__(self):
        return f"{self.ts} {self.username} {self.action} {self.entity}"


class MstUserRigMapping(models.Model):
    user_rig_mapping_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(MstUser, db_column="user_id", on_delete=models.PROTECT, related_name="rig_mappings")
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT)
    mapping_from = models.DateField()
    mapping_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "user_rig_mapping"

    def __str__(self):
        return f"{self.user.user_login_id} — {self.rig.rig_name}"


class MstUserFsCatgMapping(models.Model):
    user_fs_catg_mapping_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(
        MstUser, db_column="user_id", on_delete=models.PROTECT, related_name="fs_catg_mappings"
    )
    fs_category = models.ForeignKey(MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT)
    mapping_from = models.DateField()
    mapping_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "user_fs_catg_mapping"

    def __str__(self):
        return f"{self.user.user_login_id} — {self.fs_category.fs_category_name}"


class MstSignableDoc(models.Model):
    """A document name that can be put on Document To Sign Mapping (the old system kept these as a fixed list in its code). The name is the
    document's template name, with underscores, e.g. Offer_Ltr_Onshore; Document To Sign Mapping stores that name as text."""

    signable_doc_id = models.AutoField(primary_key=True)
    signable_doc_name = models.CharField(max_length=50)
    signable_doc_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_signable_doc"

    def __str__(self):
        return self.signable_doc_name


class DocToSignMapping(models.Model):
    doc_to_sign_id = models.AutoField(primary_key=True)
    doc_name = models.CharField(max_length=50)
    user = models.ForeignKey(
        "MstUser", db_column="user_id", null=True, blank=True, on_delete=models.PROTECT, related_name="docs_to_sign"
    )
    # Legacy stores this as a plain typed-in path (e.g. "/Images/Signatures/84.jpg"),
    # not an actual upload here — see DocToSignMapping's form.
    sign_path = models.CharField(max_length=100, null=True, blank=True)
    sign_from = models.DateField()
    sign_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "doc_to_sign_mapping"

    def __str__(self):
        return f"{self.doc_name} — {self.user}"


class MstInterviewer(models.Model):
    """Department-to-interviewer assignment with an actual uploaded
    signature image/PDF, stored under MEDIA_ROOT/interviewer_signatures/."""

    interviewer_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(MstUser, db_column="user_id", on_delete=models.PROTECT, related_name="+")
    department = models.ForeignKey(MstDepartment, db_column="dept_id", on_delete=models.PROTECT)
    sign_path = models.CharField(max_length=100, null=True, blank=True)
    active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_interviewer"

    def __str__(self):
        return f"{self.department.dept_dispname} — {self.user.user_login_id}"


class FsCatgToRigTypeMapping(models.Model):
    """Which Rig Types a Fs Category applies to — straight copy of legacy
    eos_Fs_Catg_To_Rig_Type_Mapping. First of the HR Mapping Masters group;
    not built out as its own page in legacy either."""

    fs_catg_to_rig_type_mapping_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="rig_type_mappings"
    )
    rig_type = models.ForeignKey(
        MstRigType, db_column="rig_type_id", on_delete=models.PROTECT, related_name="fs_category_mappings"
    )
    # Legacy has this blank (not even 'N') for an unchecked pairing rather
    # than a real tri-state — treated as 'N' everywhere it's read.
    mapping_active = models.CharField(max_length=1, default="N")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "fs_catg_to_rig_type_mapping"

    def __str__(self):
        return f"{self.fs_category.fs_category_name} — {self.rig_type.rig_type_name}"


class RankClassification(models.Model):
    """Straight copy of legacy eos_Rank_Classification, deduplicated on
    import — legacy has no unique constraint on Rank_Id and one rank had 34
    duplicate re-saves over the years (alternating Junior/Senior); only the
    most recently created row per rank was kept. rank_class_abrv isn't
    stored separately since it's 100% derived from rank_class ('J' -> 'Jr.',
    'S' -> 'Sr.') with no exceptions in the data."""

    RANK_CLASS_CHOICES = [("J", "Junior"), ("S", "Senior")]
    RANK_CLASS_ABRV = {"J": "Jr.", "S": "Sr."}

    rank_classification_id = models.AutoField(primary_key=True)
    rank = models.OneToOneField(
        MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="classification"
    )
    rank_class = models.CharField(max_length=1, choices=RANK_CLASS_CHOICES)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rank_classification"

    def __str__(self):
        return f"{self.rank.rank_name} — {self.get_rank_class_display()}"


class MstEmpNature(models.Model):
    emp_nature_id = models.AutoField(primary_key=True)
    emp_nature_name = models.CharField(max_length=50)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_emp_nature"

    def __str__(self):
        return self.emp_nature_name


class MstEmpType(models.Model):
    emp_type_id = models.AutoField(primary_key=True)
    emp_nature = models.ForeignKey(
        MstEmpNature, db_column="emp_nature_id", on_delete=models.PROTECT, related_name="emp_types"
    )
    emp_type_name = models.CharField(max_length=45)
    # Forward reference — MstCurrency is defined further down the file.
    currency = models.ForeignKey(
        "MstCurrency",
        db_column="currency_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="emp_types",
    )
    # Same "Extended to" shape as MstFsCategory (5 flags including the
    # unlabeled _16) — checked stores 'Y', unchecked is NULL. Only
    # business_system_id_6 (Oilfield Services) is surfaced on the form.
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_5 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_11 = models.CharField(max_length=1, null=True, blank=True)
    business_system_id_16 = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_emp_type"

    def __str__(self):
        return self.emp_type_name


class MstServType(models.Model):
    """Straight copy of legacy Mst_Serv_Type — On/Off Article, On/Off
    Period service classification. Only two "Extended to" flags exist on
    this master (Shipping/Oilfield Services), same shape as MstCert."""

    serv_type_id = models.AutoField(primary_key=True)
    serv_type_name = models.CharField(max_length=12)
    serv_type_abrv = models.CharField(max_length=5)
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)  # Shipping
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)  # Oilfield Services
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_serv_type"

    def __str__(self):
        return self.serv_type_name


class MstServSubtype(models.Model):
    """Straight copy of legacy Mst_Serv_Subtype — same two-flag "Extended
    to" shape as MstServType."""

    serv_subtype_id = models.AutoField(primary_key=True)
    serv_subtype_name = models.CharField(max_length=35)
    serv_subtype_abrv = models.CharField(max_length=5)
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)  # Shipping
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)  # Oilfield Services
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_serv_subtype"

    def __str__(self):
        return self.serv_subtype_name


class MstFsCatgToSstype(models.Model):
    """Straight copy of legacy Mst_Fs_Catg_To_SSType — which Service
    Type/Subtype combination applies to a given FS Category + Employment
    Type pairing. All four FK legs are required, matching the legacy form.
    Four "Extended to" flags (Shipping/Dredging/Oilfield Services/Offshore
    Sub Sea), same shape as MstFsCategory/MstRank."""

    catg_sstype_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="serv_subtype_mappings"
    )
    emp_type = models.ForeignKey(
        MstEmpType, db_column="emp_type_id", on_delete=models.PROTECT, related_name="serv_subtype_mappings"
    )
    serv_type = models.ForeignKey(
        MstServType, db_column="serv_type_id", on_delete=models.PROTECT, related_name="fs_catg_mappings"
    )
    serv_subtype = models.ForeignKey(
        MstServSubtype, db_column="serv_subtype_id", on_delete=models.PROTECT, related_name="fs_catg_mappings"
    )
    business_system_id_2 = models.CharField(max_length=1, null=True, blank=True)  # Shipping
    business_system_id_5 = models.CharField(max_length=1, null=True, blank=True)  # Dredging
    business_system_id_6 = models.CharField(max_length=1, null=True, blank=True)  # Oilfield Services
    business_system_id_11 = models.CharField(max_length=1, null=True, blank=True)  # Offshore Sub Sea
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_fs_catg_to_sstype"

    def __str__(self):
        return f"{self.fs_category.fs_category_name} — {self.serv_subtype.serv_subtype_name}"


class NationalityToEmpTypeMapping(models.Model):
    """Straight copy of legacy eos_Nationality_To_Emp_Type_Mapping."""

    NATIONALITY_CHOICES = [("National", "National"), ("Expat", "Expat")]

    nat_to_emp_type_map_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="nat_emp_type_mappings"
    )
    nationality = models.CharField(max_length=8, choices=NATIONALITY_CHOICES)
    emp_type = models.ForeignKey(
        MstEmpType, db_column="emp_type_id", on_delete=models.PROTECT, related_name="nationality_mappings"
    )
    active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "nationality_to_emp_type_mapping"

    def __str__(self):
        return f"{self.fs_category.fs_category_name} — {self.nationality} — {self.emp_type.emp_type_name}"


class CrewChangeRelieverMapping(models.Model):
    """Straight copy of legacy eos_Crew_Change_Reliever_Mapping — which
    Rank relieves which other Rank on crew change, per Fs Category."""

    cc_reliever_mapping_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="reliever_mappings"
    )
    rank = models.ForeignKey(
        MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="reliever_mappings_as_rank"
    )
    reliever_rank = models.ForeignKey(
        MstRank, db_column="reliever_rank_id", on_delete=models.PROTECT, related_name="reliever_mappings_as_reliever"
    )
    active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "crew_change_reliever_mapping"

    def __str__(self):
        return f"{self.rank.rank_name} — {self.reliever_rank.rank_name}"


class MstWorkgroup(models.Model):
    workgroup_id = models.AutoField(primary_key=True)
    workgroup_name = models.CharField(max_length=15)
    workgroup_order = models.IntegerField(default=0)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_workgroup"

    def __str__(self):
        return self.workgroup_name


class WkgrpIndicatorTypeMapping(models.Model):
    """Straight copy of legacy eos_Wkgrp_Indicator_Type_Mapping — first of
    the HSE Mapping Masters group."""

    wkgrp_ind_type_map_id = models.AutoField(primary_key=True)
    workgroup = models.ForeignKey(
        MstWorkgroup, db_column="workgroup_id", on_delete=models.PROTECT, related_name="indicator_type_mappings"
    )
    indicator_type = models.ForeignKey(
        MstIndicatorType, db_column="indicator_type_id", on_delete=models.PROTECT, related_name="workgroup_mappings"
    )
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "wkgrp_indicator_type_mapping"

    def __str__(self):
        return f"{self.workgroup.workgroup_name} — {self.indicator_type.indicator_type_name}"


class MstOrganisationalGrp(models.Model):
    organisational_grp_id = models.AutoField(primary_key=True)
    organisational_grp_name = models.CharField(max_length=50, blank=True)
    organisational_grp_abrv = models.CharField(max_length=10, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_organisational_grp"

    def __str__(self):
        return self.organisational_grp_name


class MstBusinessGrp(models.Model):
    business_grp_id = models.AutoField(primary_key=True)
    business_grp_name = models.CharField(max_length=50)
    parent_business_grp = models.ForeignKey(
        "self",
        db_column="parent_business_grp_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="children",
    )
    business_grp_abrv = models.CharField(max_length=15)
    business_grp_order = models.IntegerField(default=0)
    business_grp_from = models.DateField()
    business_grp_to = models.DateField(null=True, blank=True)
    business_grp_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_business_grp"

    def __str__(self):
        return self.business_grp_name


class MstCompany(models.Model):
    """Now has a real Masters page (General section). Company_PAN/TAN are
    still left out (not shown on the legacy form, unused outside SAP sync);
    SAP_Company/Cost_Center/Payroll_Area/Personnel_Area were added back in
    since the legacy form does show them, even though real data is sparse —
    Seros_Data has SAP_Company entirely NULL across all 318 rows, and only
    one row each with a Cost_Center/Payroll_Area/Personnel_Area value."""

    company_id = models.AutoField(primary_key=True)
    organisational_grp = models.ForeignKey(
        MstOrganisationalGrp, db_column="organisational_grp_id", on_delete=models.PROTECT, related_name="companies"
    )
    business_grp = models.ForeignKey(
        MstBusinessGrp, db_column="business_grp_id", on_delete=models.PROTECT, related_name="companies"
    )
    company_name = models.CharField(max_length=75)
    parent_company = models.ForeignKey(
        "self",
        db_column="parent_company_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="subsidiaries",
    )
    company_abrv = models.CharField(max_length=8)
    company_code = models.CharField(max_length=4, null=True, blank=True)
    country = models.ForeignKey(
        "MstCountry", db_column="country_id", on_delete=models.PROTECT, related_name="companies"
    )
    currency = models.ForeignKey(
        "MstCurrency", db_column="currency_id", on_delete=models.PROTECT, related_name="companies"
    )
    company_order = models.IntegerField(null=True, blank=True)
    sap_company = models.CharField(max_length=75, null=True, blank=True)
    cost_center = models.CharField(max_length=35, null=True, blank=True)
    payroll_area = models.CharField(max_length=35, null=True, blank=True)
    personnel_area = models.CharField(max_length=35, null=True, blank=True)
    company_from = models.DateField()
    company_to = models.DateField(null=True, blank=True)
    company_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_company"

    def __str__(self):
        return self.company_name


class CostCentreToCompanyMapping(models.Model):
    """Straight copy of legacy eos_Cost_Centre_To_Company_Mapping — legacy's
    own id column (Comp_To_CC_Map_Id) isn't actually unique (one value had
    two rows), so this uses a fresh auto-assigned PK instead of preserving
    it."""

    company = models.ForeignKey(
        MstCompany, db_column="company_id", on_delete=models.PROTECT, related_name="cost_centre_mappings"
    )
    cost_centre = models.ForeignKey(
        MstCostCentre, db_column="cost_centre_id", on_delete=models.PROTECT, related_name="company_mappings"
    )
    mapping_from = models.DateField()
    mapping_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cost_centre_to_company_mapping"

    def __str__(self):
        return f"{self.company.company_name} — {self.cost_centre.cost_centre_name}"


class CompanyNameChange(models.Model):
    """Straight copy of legacy eos_Company_Name_Change — tracks a company's
    name/short-name/logo assets over time, scoped by From_Date/To_Date (a
    NULL To_Date means "current"). This is the backing data for the
    still-unbuilt "which company name + logo applies to this record"
    resolver mentioned for the QHSE Incident Flash Report — see the
    project memory qhse_incident_report_dynamic_branding for that plan;
    don't build the resolver itself until that spec is confirmed, this
    model just makes the data available.

    Legacy's own PK (Company_Name_Change_Id) is preserved since it's a
    small, stable reference table (only 6 rows in Seros_Data)."""

    company_name_change_id = models.AutoField(primary_key=True)
    company = models.ForeignKey(
        MstCompany, db_column="company_id", on_delete=models.PROTECT, related_name="name_changes"
    )
    company_name = models.CharField(max_length=75)
    company_short_name = models.CharField(max_length=75, null=True, blank=True)
    image_path_header = models.CharField(max_length=75, null=True, blank=True)
    image_path_footer = models.CharField(max_length=75, null=True, blank=True)
    image_path_stamp = models.CharField(max_length=75, null=True, blank=True)
    from_date = models.DateField()
    to_date = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "company_name_change"

    def __str__(self):
        return self.company_name


class CompanyToLocationMapping(models.Model):
    """New table — no Seros_Data counterpart to copy; built fresh from the
    mentor-supplied DDL for dbo.Mst_Company_To_Location_Mapping. Its own
    PK isn't preserved (nothing existing references it), same reasoning
    as CostCentreToCompanyMapping above."""

    company = models.ForeignKey(
        MstCompany, db_column="company_id", on_delete=models.PROTECT, related_name="location_mappings"
    )
    company_loc = models.ForeignKey(
        "MstCompanyLocation", db_column="company_loc_id", on_delete=models.PROTECT, related_name="company_mappings"
    )
    # 'PROJECT' / 'REGISTER' confirmed from the legacy form's dropdown.
    comp_addr_type = models.CharField(max_length=10, null=True, blank=True)
    company_loc_mapp_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "company_to_location_mapping"

    def __str__(self):
        return f"{self.company.company_name} — {self.company_loc.company_loc_name}"


class RigSiteMapping(models.Model):
    """Straight copy of legacy eos_Rig_Site_Mapping — camp office/site
    contact details for a rig under a company, at a location."""

    rig_site_mapping_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="site_mappings")
    company = models.ForeignKey(
        MstCompany, db_column="company_id", on_delete=models.PROTECT, related_name="rig_site_mappings"
    )
    camp_office_addr = models.CharField(max_length=150)
    contact_fs_emp_1 = models.ForeignKey(
        "MstFsEmployee",
        db_column="contact_fs_emp_id_1",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="rig_site_contacts_1",
    )
    contact_tel_no_1 = models.CharField(max_length=10, null=True, blank=True)
    contact_fs_emp_2 = models.ForeignKey(
        "MstFsEmployee",
        db_column="contact_fs_emp_id_2",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="rig_site_contacts_2",
    )
    contact_tel_no_2 = models.CharField(max_length=10, null=True, blank=True)
    location = models.ForeignKey(
        "MstLocation", db_column="location_id", on_delete=models.PROTECT, related_name="rig_site_mappings"
    )
    site_from = models.DateField()
    site_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rig_site_mapping"

    def __str__(self):
        return f"{self.rig.rig_name} — {self.company.company_name}"


class RigCrewException(models.Model):
    """Straight copy of legacy eos_Rig_Crew_Exceptions — an override that
    excludes/exempts a specific Emp Type, Rank, or individual Employee
    (all optional/independent — legacy's own data only ever sets one at a
    time) from a Fs Category's normal crew rules, for a date range."""

    rig_crew_exception_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="crew_exceptions"
    )
    emp_type = models.ForeignKey(
        MstEmpType,
        db_column="emp_type_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="crew_exceptions",
    )
    rank = models.ForeignKey(
        MstRank, db_column="rank_id", null=True, blank=True, on_delete=models.PROTECT, related_name="crew_exceptions"
    )
    fs_emp = models.ForeignKey(
        "MstFsEmployee",
        db_column="fs_emp_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="crew_exceptions",
    )
    exception_from = models.DateField()
    exception_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rig_crew_exception"

    def __str__(self):
        return f"{self.fs_category.fs_category_name} exception"


class CrewScheduleException(models.Model):
    """Straight copy of legacy eos_Crew_Schedule_Exceptions — same shape as
    RigCrewException (an override targeting an Emp Type, Rank, or individual
    Employee, all optional/independent) but for crew scheduling rather than
    rig crew rules."""

    cs_exception_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(
        MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="schedule_exceptions"
    )
    emp_type = models.ForeignKey(
        MstEmpType,
        db_column="emp_type_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="schedule_exceptions",
    )
    rank = models.ForeignKey(
        MstRank,
        db_column="rank_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="schedule_exceptions",
    )
    fs_emp = models.ForeignKey(
        "MstFsEmployee",
        db_column="fs_emp_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="schedule_exceptions",
    )
    exception_from = models.DateField()
    exception_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "crew_schedule_exception"

    def __str__(self):
        return f"{self.fs_category.fs_category_name} exception"


# ── Project masters ──────────────────────────────────────────────────────────
# Location/Currency/Drilling Rate (type) are plain lookups with no CRUD page
# of their own in legacy either — they only ever populate a dropdown on the
# two real project masters below.


class MstContinent(models.Model):
    continent_id = models.AutoField(primary_key=True)
    continent_name = models.CharField(max_length=15)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_continent"

    def __str__(self):
        return self.continent_name


class MstCountry(models.Model):
    country_id = models.AutoField(primary_key=True)
    country_name = models.CharField(max_length=40)
    country_known_name = models.CharField(max_length=25)
    country_iso_cd = models.CharField(max_length=2)
    continent = models.ForeignKey(
        MstContinent,
        db_column="continent_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="countries",
    )
    country_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_country"

    def __str__(self):
        return self.country_name


class MstCountryState(models.Model):
    country_state_id = models.AutoField(primary_key=True)
    country = models.ForeignKey(
        MstCountry,
        db_column="country_id",
        on_delete=models.PROTECT,
        related_name="states",
    )
    country_state_name = models.CharField(max_length=25)
    country_state_abrv = models.CharField(max_length=2)
    country_state_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_country_state"

    def __str__(self):
        return self.country_state_name


class MstLocation(models.Model):
    location_id = models.AutoField(primary_key=True)
    location_name = models.CharField(max_length=50)
    country = models.ForeignKey(
        MstCountry,
        db_column="country_id",
        on_delete=models.PROTECT,
        related_name="locations",
    )
    country_state = models.ForeignKey(
        MstCountryState,
        db_column="country_state_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="locations",
    )
    location_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_location"

    def __str__(self):
        return self.location_name


class MstCurrency(models.Model):
    currency_id = models.AutoField(primary_key=True)
    currency_name = models.CharField(max_length=30)
    currency_abrv = models.CharField(max_length=3)
    decimal_name = models.CharField(max_length=15)
    currency_text = models.CharField(max_length=25)
    currency_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_currency"

    def __str__(self):
        return self.currency_name


class MstDrillingRate(models.Model):
    """A drilling rate *type* (e.g. "R1", "FM", "MOB") — not a rate value
    itself, that's ProjectDrillingRate."""

    drilling_rate_id = models.AutoField(primary_key=True)
    rate_code = models.CharField(max_length=20)
    rate_description = models.CharField(max_length=50, null=True, blank=True)
    rate_active = models.CharField(max_length=1, default="Y")
    # Which kind of time this rate's hours are (core/rate_classes.py): Operating, Standby, Repair, Zero Rate, Force Majeure, Rig Move. Blank = billing item.
    rate_class = models.CharField(max_length=20, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_drilling_rate"

    def __str__(self):
        return self.rate_code


class ProjectContract(models.Model):
    """A contract with an operator at a location. Real header+detail
    structure (rig assignments below are its detail lines) — gets its own
    editor UI rather than the generic single-table masters page."""

    prj_contract_id = models.AutoField(primary_key=True)
    location = models.ForeignKey(MstLocation, db_column="location_id", on_delete=models.PROTECT)
    operator = models.ForeignKey(MstOperator, db_column="operator_id", on_delete=models.PROTECT)
    prj_contract_no = models.CharField(max_length=110)
    prj_short_name = models.CharField(max_length=10, null=True, blank=True)
    prj_start_dt = models.DateField()
    prj_end_dt = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "project_contract"

    def __str__(self):
        return self.prj_contract_no


class ProjectContractDtl(models.Model):
    """A rig assigned to a contract for a date range."""

    prj_contract_dtl_id = models.AutoField(primary_key=True)
    contract = models.ForeignKey(
        ProjectContract, db_column="prj_contract_id", on_delete=models.CASCADE, related_name="lines"
    )
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT)
    rig_active_from = models.DateField()
    rig_active_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "project_contract_dtl"
        ordering = ["rig_active_from"]

    def __str__(self):
        return f"{self.contract.prj_contract_no} — {self.rig.rig_name}"


class DrillingHdr(models.Model):
    """Straight copy of legacy eos_Drilling_Hdr — one drilling-well record
    (where/when a rig moved on and started). Only the fields on the
    "Drilling Information" form are actually editable there; the rest
    (consumption/hours/completion totals) belong to a later-stage form that
    doesn't exist yet, and default to 0 until it does.

    Latitude/Longitude are kept as legacy's own packed DMS strings
    (e.g. `08°36'00.00"`, `108°49'00.00"E`) rather than structured columns —
    the frontend composes/parses degree/minute/second/hemisphere fields
    into this same format. Legacy itself never actually wrote a hemisphere
    suffix for Latitude on any of its 349 rows (a pre-existing gap, not
    reproduced going forward — this app writes both suffixes correctly)."""

    drilling_hdr_id = models.AutoField(primary_key=True)
    contract = models.ForeignKey(
        ProjectContract,
        db_column="prj_contract_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="drilling_hdrs",
    )
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="drilling_hdrs")
    latitude = models.CharField(max_length=14)
    longitude = models.CharField(max_length=14)
    location = models.CharField(max_length=25)
    total_water_depth = models.IntegerField(null=True, blank=True)
    total_depth = models.IntegerField(null=True, blank=True)
    first_anchor_down_dt = models.DateTimeField()
    distance_covered_kms_knots = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    drilling_rate = models.ForeignKey(
        MstDrillingRate,
        db_column="drilling_rate_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="drilling_hdrs",
    )
    # Not on the Drilling Information form — filled in by a later-stage
    # form (consumption/hours/completion close-out) that doesn't exist yet.
    tot_consumption_diesel = models.IntegerField(default=0)
    tot_consumption_water = models.IntegerField(default=0)
    tot_received_diesel = models.IntegerField(default=0)
    tot_received_water = models.IntegerField(default=0)
    tot_generated_water = models.IntegerField(default=0)
    tot_operating_hrs = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    tot_standby_hrs = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    tot_repair_service_hrs = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    tot_repair_rate_hrs = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    tot_zero_rate_hrs = models.DecimalField(max_digits=7, decimal_places=2, default=0)
    total_days = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    drilling_completion_dt = models.DateTimeField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "drilling_hdr"

    def __str__(self):
        return f"{self.location} — {self.rig.rig_name}"


class ProjectDrillingRate(models.Model):
    """One rate (by type) for one rig on one contract — a flat lookup
    unlike Project Contract, so it gets the generic masters page."""

    prj_drilling_rate_id = models.AutoField(primary_key=True)
    drilling_rate = models.ForeignKey(
        MstDrillingRate,
        db_column="drilling_rate_id",
        on_delete=models.PROTECT,
        related_name="rate_usages",
    )
    contract = models.ForeignKey(
        ProjectContract, db_column="prj_contract_id", on_delete=models.CASCADE, related_name="drilling_rates"
    )
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT)
    currency = models.ForeignKey(
        MstCurrency, db_column="currency_id", on_delete=models.PROTECT, null=True, blank=True
    )
    rate = models.DecimalField(max_digits=11, decimal_places=2, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "project_drilling_rate"

    def __str__(self):
        return f"{self.contract.prj_contract_no} — {self.rig.rig_name} — {self.drilling_rate.rate_code}"


# ── Drilling masters ──────────────────────────────────────────────────────────


class MstDrillingOperation(models.Model):
    drilling_ops_id = models.AutoField(primary_key=True)
    drilling_ops_code_no = models.IntegerField()
    drilling_ops_name = models.CharField(max_length=50)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_drilling_operation"

    def __str__(self):
        return self.drilling_ops_name


class MstDrillingSection(models.Model):
    drilling_section_id = models.AutoField(primary_key=True)
    drilling_section_name = models.CharField(max_length=10)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_drilling_section"

    def __str__(self):
        return self.drilling_section_name


class MstDrillingWorkShift(models.Model):
    """Morning/Evening work shift timing for one rig, optionally scoped to
    a specific contract — same (contract, rig) scoping workflow as
    ProjectDrillingRate, just for shift timings instead of rates."""

    WORK_SHIFT_CHOICES = [("M", "Morning"), ("E", "Evening")]

    drilling_work_shift_id = models.AutoField(primary_key=True)
    contract = models.ForeignKey(
        ProjectContract,
        db_column="prj_contract_id",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="work_shifts",
    )
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT)
    work_shift = models.CharField(max_length=1, choices=WORK_SHIFT_CHOICES)
    work_shift_start_time = models.TimeField()
    work_shift_end_time = models.TimeField()
    work_shift_days = models.IntegerField()
    work_shift_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_drilling_work_shift"

    def __str__(self):
        return f"{self.rig.rig_name} — {self.get_work_shift_display()}"


class DrillingDtl(models.Model):
    """Straight copy of legacy eos_Drilling_Dtl — one daily report for one
    rig ("Drilling Report" / "Daily Report" in the legacy UI). drilling_hdr
    is resolved automatically from (rig, drilling_dtl_dt) against whichever
    DrillingHdr is active for that rig on that date — the legacy form has no
    Project field of its own, only Rig + Date, exactly like this one.

    operating_hrs..drilling_meterage are computed, not user-entered — see
    core/drilling_report.py::recompute_dtl_totals, a Django port of the
    legacy TRG_Drilling_Dtl_Ops_Insert_Delete trigger (kept as a visible,
    testable function rather than reproduced as a DB trigger)."""

    CR_STATUS_CHOICES = [("F", "Finalized"), ("N", "Reopened for revision")]
    L1_STATUS_CHOICES = [("N", "Pending"), ("A", "Approved"), ("R", "Rejected")]

    drilling_dtl_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="drilling_dtls")
    drilling_hdr = models.ForeignKey(
        DrillingHdr,
        db_column="drilling_hdr_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="drilling_dtls",
    )
    drilling_dtl_dt = models.DateField()
    pob_operator = models.IntegerField()
    pob_essar = models.IntegerField()
    pob_essar_serv = models.IntegerField(null=True, blank=True)
    pob_others = models.IntegerField(null=True, blank=True)
    wind_speed = models.IntegerField()
    current_k = models.DecimalField(max_digits=2, decimal_places=1)
    at_press_mbar = models.IntegerField()
    vdl = models.IntegerField()
    avdl = models.IntegerField()
    tot_vdl = models.IntegerField()
    kg = models.DecimalField(max_digits=4, decimal_places=2)
    kg_margin = models.DecimalField(max_digits=3, decimal_places=2)
    draft = models.DecimalField(max_digits=4, decimal_places=2)
    consumption_diesel = models.IntegerField()
    consumption_water = models.IntegerField()
    received_diesel = models.IntegerField(null=True, blank=True)
    received_water = models.IntegerField(null=True, blank=True)
    generated_water = models.IntegerField(null=True, blank=True)
    # Computed — see recompute_dtl_totals.
    operating_hrs = models.DecimalField(max_digits=4, decimal_places=2, default=0)
    standby_hrs = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    repair_service_hrs = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    repair_rate_hrs = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    zero_rate_hrs = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    rig_move_hrs = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    drilling_meterage = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    remark = models.CharField(max_length=500, null=True, blank=True)
    # Auto-cleared to NULL by recompute_dtl_totals when the day has no R0/R3
    # ops rows left — same as the legacy trigger.
    downtime_reason = models.CharField(max_length=100, null=True, blank=True)
    cr_status = models.CharField(max_length=1, null=True, blank=True, choices=CR_STATUS_CHOICES)
    l1_approval_status = models.CharField(max_length=1, null=True, blank=True, choices=L1_STATUS_CHOICES)
    l1_approval_dt = models.DateField(null=True, blank=True)
    l1_user_id = models.IntegerField(null=True, blank=True)
    opened_for_revision_by = models.IntegerField(null=True, blank=True)
    opened_for_revision_dt = models.DateField(null=True, blank=True)
    # Short note an approver can attach when sending a record back to its
    # creator (Revise Previous Level) — cleared on the next finalize, same
    # lifecycle as opened_for_revision_by/dt, since it only applies to the
    # revision cycle it was written for.
    revision_note = models.CharField(max_length=500, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "drilling_dtl"
        constraints = [
            # Nothing previously stopped two daily reports for the same
            # rig+date; both would resolve to the same well and get
            # rolled into its tot_* totals, silently double-counting that
            # day. Confirmed no existing rows violate this before adding
            # it. DrillingDtlSerializer.validate() gives the friendly
            # 400 for the normal UI path; this is the DB-level backstop.
            models.UniqueConstraint(fields=["rig", "drilling_dtl_dt"], name="uniq_drilling_dtl_rig_date"),
        ]

    def __str__(self):
        return f"{self.rig.rig_name} — {self.drilling_dtl_dt}"


class DrillingDtlOps(models.Model):
    """One logged activity block within a DrillingDtl day — time range,
    what was being done (Operation/Section), depth range, and the rate it's
    billed against. Owned by its parent (CASCADE) — an ops row has no
    meaning without the day it belongs to."""

    drilling_dtl_ops_id = models.AutoField(primary_key=True)
    drilling_dtl = models.ForeignKey(
        DrillingDtl, db_column="drilling_dtl_id", on_delete=models.CASCADE, related_name="ops"
    )
    time_from = models.DateTimeField()
    time_to = models.DateTimeField()
    work_shift = models.CharField(max_length=1, choices=MstDrillingWorkShift.WORK_SHIFT_CHOICES)
    duration = models.DecimalField(max_digits=4, decimal_places=2)
    drilling_ops = models.ForeignKey(
        MstDrillingOperation, db_column="drilling_ops_id", on_delete=models.PROTECT, related_name="dtl_ops"
    )
    drilling_section = models.ForeignKey(
        MstDrillingSection, db_column="drilling_section_id", on_delete=models.PROTECT, related_name="dtl_ops"
    )
    depth_from = models.DecimalField(max_digits=6, decimal_places=2)
    depth_to = models.DecimalField(max_digits=6, decimal_places=2)
    rop_trip_mh = models.IntegerField()
    operation_desc = models.CharField(max_length=200)
    prj_drilling_rate = models.ForeignKey(
        ProjectDrillingRate, db_column="prj_drilling_rate_id", on_delete=models.PROTECT, related_name="dtl_ops"
    )
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "drilling_dtl_ops"


class EmailLog(models.Model):
    """Every outgoing email this app attempts, success or failure — a
    dedicated log rather than folded into SysAuditLog, since it carries
    fields (body, recipients, trigger context) the generic audit diff isn't
    shaped for. Written by core/mailer.py on every send attempt."""

    email_log_id = models.AutoField(primary_key=True)
    subject = models.CharField(max_length=200)
    body = models.TextField()
    recipients = models.TextField()  # comma-separated addresses actually targeted
    from_address = models.CharField(max_length=200, blank=True, default="")  # the From address the mail went out with (blank on rows from before this was kept)
    # Free-form, human-readable label for what caused THIS send, record id
    # and all (e.g. "Drilling Report #123 Finalize") — good for the detail
    # view, useless as a filter facet since it's different for every row.
    trigger = models.CharField(max_length=200, blank=True)
    # Stable category for filtering/grouping, independent of which record
    # triggered it — dotted-namespace, e.g. "drilling_report.finalize".
    # Each feature picks its own prefix as it's built (auto-alerts, custom
    # alerts, other approval codes later); nothing here enumerates the set
    # up front.
    trigger_code = models.CharField(max_length=100, blank=True, db_index=True)
    success = models.BooleanField()
    error = models.TextField(blank=True)
    # True when the acting user's own credential failed/was unavailable and
    # this send went out instead through the shared Oilfield Services
    # fallback account (settings.EMAIL_HOST_USER/PASSWORD).
    used_fallback = models.BooleanField(default=False)
    # Comma-separated filenames only, same shape as `recipients` — the
    # actual attachment content isn't kept here (it's regenerable on
    # demand, e.g. the Flash Report's own Print button), so this is purely
    # "was something attached, and what was it called."
    attachment_names = models.CharField(max_length=300, blank=True)
    sent_by_user_id = models.IntegerField(null=True, blank=True)
    sent_dt = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "sys_email_log"
        ordering = ["-sent_dt"]

    def __str__(self):
        return f"{self.subject} → {self.recipients}"


class UserMailCredential(models.Model):
    """The plaintext password submitted at this user's most recent login,
    cached so outgoing approval-notification mail can authenticate to the
    SMTP relay AS that user (the relay only allows a From: address that
    matches whoever it authenticated — confirmed against the real server).
    Overwritten on every login (core.views.AuditedTokenObtainPairView),
    cleared on logout (core.views.logout_api) — there is no independent
    expiry beyond that. Deliberately unencrypted: this app has no existing
    session/secret-store infra to build on, and matches how the legacy
    system itself handled the same problem (a stored value refreshed at
    login), per explicit direction to keep this simple rather than invent
    new security infrastructure for it."""

    user_id = models.IntegerField(primary_key=True)  # Mst_User.user_id
    password = models.CharField(max_length=500)  # encrypted (core/secret_box.py)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sys_user_mail_credential"

    def __str__(self):
        return f"MailCredential(user_id={self.user_id})"


class MailRecipientMapping(models.Model):
    """Admin-configured EXTRA recipients for one (Approval Code, Event)
    combination — on top of the fixed business-rule recipients (creator/
    approver, resolved from ApproverMappingDtl at send time, not stored
    here). Each row just attaches one existing "Alert To Users" entry to
    one event; the entry's own addressee_type (To/Cc/Bcc) decides which
    bucket it lands in. One MailAlertToUser entry can be attached to many
    events/approval codes, and reused as-is — this table adds no new
    recipient-directory concept of its own."""

    EVENT_FINALIZE = "FINALIZE"
    EVENT_APPROVE = "APPROVE"
    EVENT_REJECT = "REJECT"
    EVENT_REVISE_PREVIOUS = "REVISE_PREVIOUS"
    EVENT_CHOICES = [
        (EVENT_FINALIZE, "Finalize"),
        (EVENT_APPROVE, "Approve"),
        (EVENT_REJECT, "Reject"),
        (EVENT_REVISE_PREVIOUS, "Revise Previous Level"),
    ]

    mail_recipient_mapping_id = models.AutoField(primary_key=True)
    approval_code = models.ForeignKey(
        "MstApprovalCode",
        db_column="approval_code_id",
        on_delete=models.PROTECT,
        related_name="mail_recipient_mappings",
    )
    event_type = models.CharField(max_length=20, choices=EVENT_CHOICES)
    mail_alert_to_user = models.ForeignKey(
        MailAlertToUser,
        db_column="mail_alert_to_user_id",
        on_delete=models.PROTECT,
        related_name="recipient_mappings",
    )
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mail_recipient_mapping"

    def __str__(self):
        return f"{self.approval_code.approval_code} / {self.event_type} → {self.mail_alert_to_user.email_addr}"


class NotificationTrigger(models.Model):
    """Generic (entity_key, action) -> MailAlertDtl mapping, new in this
    app — legacy hardcoded every one of these at its own call site (a raw
    Alert_Id literal baked into each screen's code, confirmed across 40+
    'U'-type rows in Mail_Alert_Dtl, e.g. Alert_Id 240 for Incident create).
    This table exists so a new "notify on X" feature is one config row
    plus one call to notification_triggers.trigger(), not a new hardcoded
    id. Deliberately separate from MailRecipientMapping, which is scoped
    to the Drilling Report approval workflow's own fixed EVENT_CHOICES —
    this is for anything else, keyed by entity_key/action instead.

    Recipients aren't stored here — they're MailAlertToUser rows already
    scoped by alert_id (see notification_triggers.resolve_alert_recipients),
    same table MailRecipientMapping also points into."""

    notification_trigger_id = models.AutoField(primary_key=True)
    entity_key = models.CharField(max_length=60)
    action = models.CharField(max_length=40)
    alert = models.ForeignKey(
        MailAlertDtl, db_column="alert_id", on_delete=models.PROTECT, related_name="notification_triggers"
    )
    notification_trigger_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notification_trigger"
        constraints = [
            models.UniqueConstraint(fields=["entity_key", "action"], name="uniq_notification_trigger_entity_action")
        ]

    def __str__(self):
        return f"{self.entity_key}.{self.action} -> {self.alert.alert_name}"


# ── Incidents ─────────────────────────────────────────────────────────────


class MstWorkLocation(models.Model):
    work_location_id = models.AutoField(primary_key=True)
    work_location = models.CharField(max_length=45)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_work_location"

    def __str__(self):
        return self.work_location


class MstIncidentType(models.Model):
    incident_type_id = models.AutoField(primary_key=True)
    incident_type = models.CharField(max_length=50)
    incident_abrv = models.CharField(max_length=5)
    # Which incident types appear as a row on MIS Monthly HSE Return's
    # Incidents tab — legacy scoped the same report to a subset of types via
    # a Business_System_Id_6='Y' flag; some of ours (Civil Disturbance,
    # High Potential Incident, Security Incident, Traffic,
    # "Environmental Incident < 100 ltrs") were never part of that subset.
    show_on_mis_hse_report = models.CharField(max_length=1, default="N")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_incident_type"

    def __str__(self):
        return self.incident_type


class MstIncidentCause(models.Model):
    incident_cause_id = models.AutoField(primary_key=True)
    incident_cause_desc = models.CharField(max_length=65)
    # 'I' = Immediate, 'R' = Root, 'B' = Both — legacy's Incident_Cause_Category
    # flag; the same lookup backs both Incident.immediate_incident_cause and
    # IncidentRootCause.root_cause depending on this flag.
    incident_cause_category = models.CharField(max_length=1)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_incident_cause"

    def __str__(self):
        return self.incident_cause_desc


class MstIncidentSubcause(models.Model):
    incident_subcause_id = models.AutoField(primary_key=True)
    incident_subcause = models.CharField(max_length=75)
    incident_cause = models.ForeignKey(
        MstIncidentCause,
        db_column="incident_cause_id",
        on_delete=models.PROTECT,
        related_name="subcauses",
    )
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_incident_subcause"

    def __str__(self):
        return self.incident_subcause


class MstFinancialYear(models.Model):
    financial_year_id = models.AutoField(primary_key=True)
    fin_year_from = models.DateField()
    fin_year_to = models.DateField()
    fin_year_text = models.CharField(max_length=9)
    fin_year_subtext = models.CharField(max_length=5)
    assessment_year = models.CharField(max_length=9)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_financial_year"

    def __str__(self):
        return self.fin_year_text


class Incident(models.Model):
    """Straight copy of legacy eos_Incident_Details — the first of the
    operational (non-master) data-entry tables being migrated, starting
    with just the table structure/FKs; no CRUD page yet."""

    incident_id = models.AutoField(primary_key=True)
    work_location = models.ForeignKey(
        MstWorkLocation,
        db_column="work_location_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    rig = models.ForeignKey(
        MstRig, db_column="rig_id", null=True, blank=True, on_delete=models.PROTECT, related_name="incidents"
    )
    unit_name = models.CharField(max_length=35, null=True, blank=True)
    rig_incident_no = models.CharField(max_length=20, null=True, blank=True)
    incident_no = models.IntegerField()
    incident_date = models.DateTimeField()
    financial_year = models.ForeignKey(
        MstFinancialYear, db_column="financial_year_id", on_delete=models.PROTECT, related_name="incidents"
    )
    country = models.ForeignKey(
        MstCountry, db_column="country_id", null=True, blank=True, on_delete=models.PROTECT, related_name="incidents"
    )
    well_no = models.CharField(max_length=20, null=True, blank=True)
    drilling_superintendent = models.CharField(max_length=40, null=True, blank=True)
    safety_officer = models.CharField(max_length=40, null=True, blank=True)
    incident_party = models.CharField(max_length=3, null=True, blank=True)
    incident_descr = models.CharField(max_length=1000)
    incident_severity_potential = models.CharField(max_length=1, null=True, blank=True)
    incident_severity = models.CharField(max_length=1)
    incident_type = models.ForeignKey(
        MstIncidentType, db_column="incident_type_id", on_delete=models.PROTECT, related_name="incidents"
    )
    immediate_incident_cause = models.ForeignKey(
        MstIncidentCause,
        db_column="immediate_incident_cause_id",
        on_delete=models.PROTECT,
        related_name="incidents_as_cause",
    )
    immediate_incident_cause_2 = models.ForeignKey(
        MstIncidentCause,
        db_column="immediate_incident_cause_id_2",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents_as_cause_2",
    )
    immediate_cause_descr = models.CharField(max_length=500, null=True, blank=True)
    rig_operation = models.ForeignKey(
        MstRigOperation,
        db_column="rig_operation_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    contact_expo_type = models.ForeignKey(
        MstContactExposureType,
        db_column="contact_expo_type_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    corrective_action = models.CharField(max_length=300, null=True, blank=True)
    preventive_action = models.CharField(max_length=250, null=True, blank=True)
    npt_hrs_loss = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    manhours_loss = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    financial_loss_currency = models.ForeignKey(
        MstCurrency,
        db_column="financial_loss_currency_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    financial_loss_amt = models.IntegerField(null=True, blank=True)
    exchange_rate = models.DecimalField(max_digits=7, decimal_places=4, null=True, blank=True)
    financial_loss_bc_amt = models.IntegerField(null=True, blank=True)
    comments = models.CharField(max_length=200, null=True, blank=True)
    third_party = models.CharField(max_length=3, null=True, blank=True)
    contractor = models.ForeignKey(
        MstContractor,
        db_column="contractor_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    operator = models.ForeignKey(
        MstOperator, db_column="operator_id", null=True, blank=True, on_delete=models.PROTECT, related_name="incidents"
    )
    incident_reported_dt = models.DateTimeField(null=True, blank=True)
    person_injured = models.CharField(max_length=1, null=True, blank=True)
    fs_emp = models.ForeignKey(
        "MstFsEmployee", db_column="fs_emp_id", null=True, blank=True, on_delete=models.PROTECT, related_name="incidents"
    )
    emp_name = models.CharField(max_length=75, null=True, blank=True)
    rank = models.ForeignKey(
        MstRank,
        db_column="rank_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents",
    )
    rank_name = models.CharField(max_length=35, null=True, blank=True)
    total_rig_exp_months = models.IntegerField(null=True, blank=True)
    part_of_body_1 = models.ForeignKey(
        MstPartsOfBody,
        db_column="part_of_body_id_1",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents_as_pob1",
    )
    part_of_body_2 = models.ForeignKey(
        MstPartsOfBody,
        db_column="part_of_body_id_2",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents_as_pob2",
    )
    part_of_body_3 = models.ForeignKey(
        MstPartsOfBody,
        db_column="part_of_body_id_3",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents_as_pob3",
    )
    part_of_body_4 = models.ForeignKey(
        MstPartsOfBody,
        db_column="part_of_body_id_4",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents_as_pob4",
    )
    reported_by = models.CharField(max_length=50, null=True, blank=True)
    rptd_by_rank = models.ForeignKey(
        MstRank,
        db_column="rptd_by_rank_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="incidents_as_reporter",
    )
    dms_path_qhse = models.CharField(max_length=250, null=True, blank=True)
    marked_as_deleted = models.CharField(max_length=1, null=True, blank=True)
    deleted_remarks = models.CharField(max_length=100, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "incident"

    def __str__(self):
        return f"{self.incident_no} — {self.incident_date:%Y-%m-%d}"


class IncidentAction(models.Model):
    """Corrective/preventive action items tracked against one Incident —
    straight copy of legacy eos_Incident_Actions."""

    incident_action_id = models.AutoField(primary_key=True)
    incident = models.ForeignKey(
        Incident, db_column="incident_id", on_delete=models.CASCADE, related_name="actions"
    )
    action_recommended = models.CharField(max_length=500)
    action_taken = models.CharField(max_length=250, null=True, blank=True)
    action_party = models.CharField(max_length=100)
    target_date = models.DateField(null=True, blank=True)
    completion_dt = models.DateField(null=True, blank=True)
    # Legacy's Action_Status is a free 2-char code (e.g. 'O'/'C') — kept as-is
    # rather than guessing at a choices set with no reference doc for it.
    action_status = models.CharField(max_length=2)
    marked_as_deleted = models.CharField(max_length=1, null=True, blank=True)
    deleted_remarks = models.CharField(max_length=100, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "incident_action"

    def __str__(self):
        return f"{self.incident} — {self.action_recommended[:40]}"


class IncidentPhoto(models.Model):
    """Straight copy of legacy eos_Incident_Photos — a photo attachment path
    per Incident."""

    incident_photo_id = models.AutoField(primary_key=True)
    incident = models.ForeignKey(
        Incident, db_column="incident_id", on_delete=models.CASCADE, related_name="photos"
    )
    incident_photo_path = models.CharField(max_length=50)
    incident_photo_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "incident_photo"

    def __str__(self):
        return f"{self.incident} — {self.incident_photo_path}"


class IncidentRootCause(models.Model):
    """Straight copy of legacy eos_Incident_Root_Cause — one or more root
    causes recorded against an Incident, each with an optional subcause."""

    incident_root_cause_id = models.AutoField(primary_key=True)
    incident = models.ForeignKey(
        Incident, db_column="incident_id", on_delete=models.CASCADE, related_name="root_causes"
    )
    root_cause = models.ForeignKey(
        MstIncidentCause, db_column="root_cause_id", on_delete=models.PROTECT, related_name="as_root_cause"
    )
    root_subcause = models.ForeignKey(
        MstIncidentSubcause,
        db_column="root_subcause_id",
        on_delete=models.PROTECT,
        related_name="as_root_subcause",
    )
    root_subcause_others = models.CharField(max_length=100, null=True, blank=True)
    marked_as_deleted = models.CharField(max_length=1, null=True, blank=True)
    deleted_remarks = models.CharField(max_length=100, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "incident_root_cause"

    def __str__(self):
        return f"{self.incident} — {self.root_cause}"


class OtherQhseAction(models.Model):
    """Straight copy of legacy eos_Other_QHSE_Actions. Despite the legacy
    Incident Dashboard labeling this pivot "ICR Actions", the table has
    nothing to do with Incident Root Cause — it's a standalone QHSE action
    log (safety meetings, audits, drills, etc, categorized via
    MstQhseCategory) that happens to also carry an "ICR No." the way an
    incident's corrective action would. Not linked to Incident at all."""

    other_qhse_action_id = models.AutoField(primary_key=True)
    qhse_category = models.ForeignKey(
        MstQhseCategory, db_column="qhse_category_id", on_delete=models.PROTECT, related_name="other_qhse_actions"
    )
    icr_no = models.CharField(max_length=15)
    other_qhse_action_dt = models.DateField()
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="other_qhse_actions")
    action_recommended = models.CharField(max_length=500)
    action_taken = models.CharField(max_length=250, null=True, blank=True)
    action_party = models.CharField(max_length=100)
    target_date = models.DateField(null=True, blank=True)
    completion_dt = models.DateField(null=True, blank=True)
    action_status = models.CharField(max_length=2)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "other_qhse_action"

    def __str__(self):
        return f"{self.icr_no} — {self.rig.rig_name}"


# ── Hazard Cards ──────────────────────────────────────────────────────────


class HazardCard(models.Model):
    """Straight copy of legacy eos_Hazard_ID_Card — a hazard/near-miss
    observation card raised against a project contract's rig. Every FK
    target already existed as a master by the time this was built, so
    unlike Incident there was no lookup-table gap to fill first."""

    haz_card_id = models.AutoField(primary_key=True)
    haz_id_card_no = models.IntegerField(null=True, blank=True)
    contract = models.ForeignKey(
        ProjectContract, db_column="prj_contract_id", on_delete=models.PROTECT, related_name="hazard_cards"
    )
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="hazard_cards")
    event_dt = models.DateTimeField()
    reported_by_party = models.CharField(max_length=15)
    reported_by_fs_emp = models.ForeignKey(
        "MstFsEmployee",
        db_column="reported_by_fs_emp_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="hazard_cards_reported",
    )
    reported_by_name = models.CharField(max_length=30, null=True, blank=True)
    work_location = models.ForeignKey(
        MstWorkLocation, db_column="work_location_id", on_delete=models.PROTECT, related_name="hazard_cards"
    )
    haz_type = models.ForeignKey(
        MstHazardType, db_column="haz_type_id", on_delete=models.PROTECT, related_name="hazard_cards"
    )
    timeout_for_safety = models.CharField(max_length=1)
    hazard_desc = models.CharField(max_length=200)
    action_taken = models.CharField(max_length=200, null=True, blank=True)
    # NOT Mst_Department — legacy's Responsible Dept picker for this form
    # reads Mst_Vessel_Dept (Drilling/Subsea/Operations/...), a different,
    # smaller table than the general-purpose org department master. Every
    # imported resp_dept_id value (4-10) only makes sense as a
    # MstVesselDept id (MstDepartment has 222 rows in a disjoint id range).
    resp_dept = models.ForeignKey(
        MstVesselDept, db_column="resp_dept_id", on_delete=models.PROTECT, related_name="hazard_cards"
    )
    resp_rank = models.ForeignKey(
        MstRank, db_column="resp_rank_id", on_delete=models.PROTECT, related_name="hazard_cards"
    )
    close_out_dt = models.DateTimeField(null=True, blank=True)
    haz_id_card_status = models.CharField(max_length=1)
    marked_as_deleted = models.CharField(max_length=1, null=True, blank=True)
    deleted_remarks = models.CharField(max_length=100, null=True, blank=True)
    # Client_Key_Id/MAC_Address are legacy's offline-client-sync bookkeeping
    # (which field device/session captured the card), not a domain
    # relationship — kept as a plain id like cr_user_id/mod_user_id.
    client_key_id = models.IntegerField(null=True, blank=True)
    mac_address = models.CharField(max_length=20, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hazard_card"
        indexes = [
            # The list is newest-first (and can sort by card number); without these
            # SQL Server sorts all 31,000+ cards on every page.
            models.Index(fields=["event_dt"], name="hazard_card_event_dt_idx"),
            models.Index(fields=["haz_id_card_no"], name="hazard_card_no_idx"),
        ]

    def __str__(self):
        return f"{self.haz_id_card_no} — {self.event_dt:%Y-%m-%d}"


# ── IT Module lookups ─────────────────────────────────────────────────────


class MstVendorType(models.Model):
    vendor_type_id = models.AutoField(primary_key=True)
    vendor_type_name = models.CharField(max_length=40)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_vendor_type"

    def __str__(self):
        return self.vendor_type_name


class MstCompanyLocType(models.Model):
    """Backend-only lookup feeding Company Location's Type dropdown — no
    Masters nav page of its own; new values are added directly via Django
    admin. This is the exact case flagged for upgrading: legacy hardcoded
    this list (O/H/P), so it needed to become admin-editable instead.

    Company Location itself keeps no real FK to this table — it just
    stores company_loc_type_code as a plain string, same shape as the
    legacy single-letter code, so existing data (O/H/P) needed no
    migration at all; this only widens what a *new* code can be."""

    company_loc_type_id = models.AutoField(primary_key=True)
    company_loc_type_code = models.CharField(max_length=20, unique=True)
    company_loc_type_name = models.CharField(max_length=50)
    company_loc_type_order = models.IntegerField(default=0)
    company_loc_type_active = models.CharField(max_length=1, default="Y")
    cr_dt = models.DateTimeField(auto_now_add=True)
    mod_dt = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "mst_company_loc_type"
        ordering = ["company_loc_type_order"]

    def __str__(self):
        return self.company_loc_type_name


class MstCompanyLocOwnership(models.Model):
    """Same idea as MstCompanyLocType, for Company Location's Ownership
    dropdown — admin-editable, no real FK from Company Location (which
    just stores company_loc_ownership_code as a plain string)."""

    company_loc_ownership_id = models.AutoField(primary_key=True)
    company_loc_ownership_code = models.CharField(max_length=20, unique=True)
    company_loc_ownership_name = models.CharField(max_length=50)
    company_loc_ownership_order = models.IntegerField(default=0)
    company_loc_ownership_active = models.CharField(max_length=1, default="Y")
    cr_dt = models.DateTimeField(auto_now_add=True)
    mod_dt = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "mst_company_loc_ownership"
        ordering = ["company_loc_ownership_order"]

    def __str__(self):
        return self.company_loc_ownership_name


class MstCompanyLocation(models.Model):
    """Has a real Masters page (General section). Still drops legacy's
    EssarNet telephony-integration flag (not shown on the legacy form) —
    but VOIP Code *is* shown there, so it's kept as company_loc_voip_code."""

    company_loc_id = models.AutoField(primary_key=True)
    company_loc_name = models.CharField(max_length=75)
    company_loc_abrv = models.CharField(max_length=8, null=True, blank=True)
    company_loc_address = models.CharField(max_length=150, null=True, blank=True)
    location = models.ForeignKey(
        "MstLocation", db_column="location_id", on_delete=models.PROTECT, related_name="company_locations"
    )
    postal_code = models.CharField(max_length=10, null=True, blank=True)
    country = models.ForeignKey(
        "MstCountry", db_column="country_id", on_delete=models.PROTECT, related_name="company_locations"
    )
    # Legacy stores these as one freeform DMS string per axis (e.g.
    # 18°58'00.00" / 072°49'00.00"E) — the legacy form splits that into
    # Degree/Minutes/Zone sub-fields purely for editing, there's no
    # separate underlying column per part.
    latitude = models.CharField(max_length=14, null=True, blank=True)
    longitude = models.CharField(max_length=14, null=True, blank=True)
    company_loc_voip_code = models.IntegerField(null=True, blank=True)
    # Plain code strings, not FKs — see MstCompanyLocType/MstCompanyLocOwnership
    # above for the admin-editable list of valid codes+labels each feeds.
    # Widened from legacy's 1-char columns so a newly-admin-added code
    # isn't stuck at a single letter; existing O/H/P-style values are
    # untouched, just sitting in a roomier column now.
    company_loc_type = models.CharField(max_length=20)
    company_loc_ownership = models.CharField(max_length=20, null=True, blank=True)
    company_loc_order = models.IntegerField(default=0)
    company_loc_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_company_location"

    def __str__(self):
        return self.company_loc_name


class MstxVendor(models.Model):
    """Kept to the columns that matter for identifying/using a vendor —
    drops legacy's SAP/business-system integration flags."""

    vendor_id = models.AutoField(primary_key=True)
    vendor_name = models.CharField(max_length=50)
    vendor_type = models.ForeignKey(
        MstVendorType, db_column="vendor_type_id", on_delete=models.PROTECT, related_name="vendors"
    )
    vendor_sap_code = models.IntegerField(null=True, blank=True)
    vendor_address = models.CharField(max_length=200, null=True, blank=True)
    country = models.ForeignKey(
        "MstCountry", db_column="country_id", on_delete=models.PROTECT, related_name="vendors"
    )
    vendor_tel_no = models.CharField(max_length=50, null=True, blank=True)
    vendor_email = models.EmailField(max_length=50, null=True, blank=True)
    currency = models.ForeignKey(
        "MstCurrency", db_column="currency_id", on_delete=models.PROTECT, related_name="vendors"
    )
    vendor_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mstx_vendor"

    def __str__(self):
        return self.vendor_name


class MstItAssetMfg(models.Model):
    it_asset_mfg_id = models.AutoField(primary_key=True)
    it_asset_mfg_name = models.CharField(max_length=30)
    it_asset_mfg_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_it_asset_mfg"

    def __str__(self):
        return self.it_asset_mfg_name


class MstItAssetType(models.Model):
    it_asset_type_id = models.AutoField(primary_key=True)
    it_asset_type_name = models.CharField(max_length=20)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_it_asset_type"

    def __str__(self):
        return self.it_asset_type_name


class MstItAssetSubtype(models.Model):
    it_asset_subtype_id = models.AutoField(primary_key=True)
    it_asset_type = models.ForeignKey(
        MstItAssetType, db_column="it_asset_type_id", on_delete=models.PROTECT, related_name="subtypes"
    )
    it_asset_subtype_name = models.CharField(max_length=30)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_it_asset_subtype"

    def __str__(self):
        return self.it_asset_subtype_name


class MstItAssetModel(models.Model):
    it_asset_model_id = models.AutoField(primary_key=True)
    it_asset_mfg = models.ForeignKey(
        MstItAssetMfg, db_column="it_asset_mfg_id", on_delete=models.PROTECT, related_name="models"
    )
    it_asset_subtype = models.ForeignKey(
        MstItAssetSubtype, db_column="it_asset_subtype_id", on_delete=models.PROTECT, related_name="models"
    )
    it_asset_model_name = models.CharField(max_length=50)
    it_asset_model_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_it_asset_model"

    def __str__(self):
        return self.it_asset_model_name


class MstItAccessory(models.Model):
    it_accessory_id = models.AutoField(primary_key=True)
    it_accessory_name = models.CharField(max_length=30)
    it_accessory_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_it_accessory"

    def __str__(self):
        return self.it_accessory_name


class MstItApplicationType(models.Model):
    it_appl_type_id = models.AutoField(primary_key=True)
    it_appl_type_name = models.CharField(max_length=20)
    max_resources = models.IntegerField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_it_application_type"

    def __str__(self):
        return self.it_appl_type_name


class MstItApplicationSubtype(models.Model):
    it_appl_subtype_id = models.AutoField(primary_key=True)
    it_appl_type = models.ForeignKey(
        MstItApplicationType, db_column="it_appl_type_id", on_delete=models.PROTECT, related_name="subtypes"
    )
    it_appl_subtype_name = models.CharField(max_length=40)
    max_resources = models.IntegerField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_it_application_subtype"

    def __str__(self):
        return self.it_appl_subtype_name


class MstItAsset(models.Model):
    """Straight copy of legacy it_Mst_IT_Asset. it_asset_model/it_asset_mfg
    are nullable despite legacy's NOT NULL columns: 10 of 10786 rows
    reference model ids (435-438) or a mfg id (45) that don't exist even in
    the raw legacy lookup tables — genuine dangling references, nulled out
    on import rather than blocking the whole table (same handling as
    Incident's dangling Rig_Operation_Id/Contact_Expo_Type_Id)."""

    it_asset_id = models.AutoField(primary_key=True)
    it_asset_model = models.ForeignKey(
        MstItAssetModel,
        db_column="it_asset_model_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assets",
    )
    it_asset_type = models.ForeignKey(
        MstItAssetType, db_column="it_asset_type_id", on_delete=models.PROTECT, related_name="assets"
    )
    it_asset_subtype = models.ForeignKey(
        MstItAssetSubtype, db_column="it_asset_subtype_id", on_delete=models.PROTECT, related_name="assets"
    )
    it_asset_mfg = models.ForeignKey(
        MstItAssetMfg,
        db_column="it_asset_mfg_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="assets",
    )
    own_company = models.ForeignKey(
        MstCompany, db_column="own_company_id", on_delete=models.PROTECT, related_name="owned_it_assets"
    )
    it_asset_mac_addr = models.CharField(max_length=17, null=True, blank=True)
    it_asset_sr_no = models.CharField(max_length=40)
    it_asset_tag = models.CharField(max_length=40, null=True, blank=True)
    it_asset_sap_code = models.CharField(max_length=10, null=True, blank=True)
    it_asset_ram = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    it_asset_hdd = models.IntegerField(null=True, blank=True)
    it_asset_particulars = models.CharField(max_length=75, null=True, blank=True)
    it_asset_product_no = models.CharField(max_length=40, null=True, blank=True)
    cur_company = models.ForeignKey(
        MstCompany, db_column="cur_company_id", on_delete=models.PROTECT, related_name="held_it_assets"
    )
    cur_holder_name = models.CharField(max_length=100, null=True, blank=True)
    department = models.ForeignKey(
        MstDepartment,
        db_column="dept_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="it_assets",
    )
    company_loc = models.ForeignKey(
        MstCompanyLocation,
        db_column="company_loc_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="it_assets",
    )
    po_no = models.CharField(max_length=20, null=True, blank=True)
    po_dt = models.DateField(null=True, blank=True)
    vendor = models.ForeignKey(
        MstxVendor, db_column="vendor_id", null=True, blank=True, on_delete=models.PROTECT, related_name="it_assets"
    )
    invoice_no = models.CharField(max_length=20, null=True, blank=True)
    it_asset_pur_dt = models.DateField(null=True, blank=True)
    it_asset_warranty_upto = models.DateField(null=True, blank=True)
    it_asset_amc_dt = models.DateField(null=True, blank=True)
    # Legacy free code (e.g. 'E'=Employee/'V'=Vessel/'C'=Common) — kept as-is,
    # no reference doc for the full choice set.
    it_asset_holder_type = models.CharField(max_length=1)
    remarks = models.CharField(max_length=75, null=True, blank=True)
    it_asset_allocated = models.CharField(max_length=1)
    it_asset_active = models.CharField(max_length=1, default="Y")
    # Set (and cleared) only by the Mark as Scrap / Unscrap actions — the
    # real signal for the Scrap filter bucket, kept separate from
    # it_asset_active so "inactive for some other reason" doesn't get
    # mistaken for scrapped.
    it_asset_scrap_dt = models.DateField(null=True, blank=True)
    # Same idea as it_asset_scrap_dt but for Mark as Lost / Unlost — a
    # separate bucket, not a second flavour of scrap.
    it_asset_lost_dt = models.DateField(null=True, blank=True)
    it_asset_to_dt = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_it_asset"

    def __str__(self):
        return self.it_asset_sr_no


class ItAssetHolder(models.Model):
    """Straight copy of legacy it_IT_Asset_Holder — the holder history for
    one IT Asset. Vessel_Id is carried over as a raw int (not FK'd — the
    Vessel master itself was ruled out of scope, see MstItAsset's note on
    Own_Ship_Co_Id/Mgr_Ship_Co_Id), same as legacy."""

    it_asset_holder_id = models.AutoField(primary_key=True)
    it_asset = models.ForeignKey(
        MstItAsset, db_column="it_asset_id", on_delete=models.CASCADE, related_name="holders"
    )
    it_asset_holder_from = models.DateField()
    holder_company = models.ForeignKey(
        MstCompany, db_column="holder_company_id", on_delete=models.PROTECT, related_name="it_asset_holdings"
    )
    # Added alongside emp (not replacing it) — emp_id only resolves for
    # people with an HR record, but plenty of real system users who hold
    # assets don't have one (206 active users, e.g. Savita Bodake). The
    # Employee picker now searches Mst_User and writes here; it still
    # derives emp_id too when the picked user has one, so old emp-based
    # lookups keep working going forward. Existing historical rows keep
    # using emp/holder_name only — this stays null for those.
    holder_user = models.ForeignKey(
        MstUser,
        db_column="holder_user_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="it_asset_holdings",
    )
    department = models.ForeignKey(
        MstDepartment,
        db_column="dept_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="it_asset_holdings",
    )
    company_loc = models.ForeignKey(
        MstCompanyLocation,
        db_column="company_loc_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="it_asset_holdings",
    )
    holder_name = models.CharField(max_length=100, null=True, blank=True)
    holder_remark = models.CharField(max_length=150, null=True, blank=True)
    vessel_id = models.IntegerField(null=True, blank=True)
    # DateTimeField (not DateField) so a system-closed assignment (Remove
    # Assignment / Reassign / Mark as Scrap — all stamp timezone.now()) is
    # unambiguously "ended" the instant it happens, rather than remaining
    # "ongoing" for the rest of that same calendar day. A manually-entered
    # end date from the edit form is normalized to that day's 23:59:59 —
    # see ItAssetHolderFormPage's handleSave — so it still reads as
    # "ongoing through end of day" the way a plain date would.
    it_asset_holder_to = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "it_asset_holder"

    def __str__(self):
        return f"{self.it_asset} — {self.holder_name or 'Common'}"


class ItAccessoryHolder(models.Model):
    """Straight copy of legacy it_IT_Accessory_Holder — standalone
    accessory (not linked to a specific Mst_IT_Asset row)."""

    it_accessory_holder_id = models.AutoField(primary_key=True)
    it_accessory = models.ForeignKey(
        MstItAccessory, db_column="it_accessory_id", on_delete=models.PROTECT, related_name="holders"
    )
    it_accessory_holder_name = models.CharField(max_length=100, null=True, blank=True)
    it_asset_mfg = models.ForeignKey(
        MstItAssetMfg,
        db_column="it_asset_mfg_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="accessory_holdings",
    )
    it_accessory_model = models.CharField(max_length=20, null=True, blank=True)
    it_accessory_sr_no = models.CharField(max_length=40, null=True, blank=True)
    it_accessory_product_no = models.CharField(max_length=40, null=True, blank=True)
    it_accessory_holder_from = models.DateField()
    it_accessory_holder_remark = models.CharField(max_length=50, null=True, blank=True)
    it_accessory_holder_to = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "it_accessory_holder"

    def __str__(self):
        return f"{self.it_accessory} — {self.it_accessory_holder_name or '—'}"


class PermissionPreset(models.Model):
    """A named, reusable selection of menu_key -> {view,add,edit,delete,export}
    flags an app admin can save from the User Rights grid and later apply to
    any other user in one click — it only pre-fills that user's grid in the
    browser, the real Save button still has to be clicked to persist it.

    `menus_json` holds the selection as a JSON string in a plain TextField
    rather than a native JSON column: prod runs on SQL Server (dev is MySQL),
    and hand-rolled JSON via a TextField sidesteps any dialect-specific JSON
    column support question entirely."""

    preset_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.CharField(max_length=255, null=True, blank=True)
    menus_json = models.TextField()
    created_by_user_id = models.IntegerField(null=True, blank=True)
    cr_dt = models.DateTimeField(auto_now_add=True)
    mod_dt = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "sys_permission_preset"
        ordering = ["name"]

    def __str__(self):
        return self.name


# ── Approval engine ──────────────────────────────────────────────────────
# Generic multi-level creator/approver workflow, reused across every
# approval-driven transaction form (Drilling Dtl is Approval_Code_Id 9, but
# the legacy data has 10 other codes too — Material Requisition, GRN,
# Invoice, Contract, Overtime, etc.). Built once here rather than baked into
# Drilling Report specifically, so the next approval-driven form only has to
# add its own Approval_Code row, not new machinery.


class MstApprovalCode(models.Model):
    """One row per approval-driven module (e.g. DRILLING_DTL, GRN,
    OFFER_LETTER) — what Approver Mapping and Approver Mapping Dtl scope
    their rows to."""

    approval_code_id = models.AutoField(primary_key=True)
    approval_code = models.CharField(max_length=20)
    approval_desc = models.CharField(max_length=150)
    approval_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_approval_code"
        ordering = ["approval_code"]

    def __str__(self):
        return self.approval_code


class ApproverMapping(models.Model):
    """One user's role (at one approval level) for one Approval Code —
    header row for the nested Rig/Dept scoping grid in ApproverMappingDtl."""

    approver_mapping_id = models.AutoField(primary_key=True)
    approval_code = models.ForeignKey(
        MstApprovalCode,
        db_column="approval_code_id",
        on_delete=models.PROTECT,
        related_name="approver_mappings",
    )
    approver_user = models.ForeignKey(
        MstUser,
        db_column="approver_user_id",
        on_delete=models.PROTECT,
        related_name="approver_mappings",
    )
    approver_level = models.IntegerField()
    # Legacy convention (same as several other flags imported this project):
    # blank/NULL means Inactive, only an explicit 'Y' means Active — never
    # an explicit 'N' in the real data.
    approver_active = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "approver_mapping"

    def __str__(self):
        return f"{self.approval_code.approval_code} — {self.approver_user.user_login_id} (L{self.approver_level})"


class ApproverMappingDtl(models.Model):
    """Rig/Dept scope + per-scope capability flags (Receive Mail / Approve /
    Open For Revision / Create) for one ApproverMapping row. Owned by its
    parent (CASCADE) — these rows have no meaning without the mapping they
    scope, unlike every other FK convention in this app where the referenced
    master is protected from deletion."""

    approver_mapping_dtl_id = models.AutoField(primary_key=True)
    approver_mapping = models.ForeignKey(
        ApproverMapping,
        db_column="approver_mapping_id",
        on_delete=models.CASCADE,
        related_name="details",
    )
    rig = models.ForeignKey(
        MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="approver_mapping_dtls"
    )
    dept = models.ForeignKey(
        MstDepartment,
        db_column="dept_id",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="approver_mapping_dtls",
    )
    receive_mail = models.CharField(max_length=1, null=True, blank=True)
    approve_yn = models.CharField(max_length=1, null=True, blank=True)
    open_for_revision_yn = models.CharField(max_length=1, null=True, blank=True)
    create_yn = models.CharField(max_length=1, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "approver_mapping_dtl"


# ── QHSE ──────────────────────────────────────────────────────────────────


class RigCert(models.Model):
    """QHSE → Rig Certificates. Rebuild of legacy eos_Buss_Cert_Dtl — a
    certificate (Mst_Buss_Cert) issued to a rig by an authority
    (Mst_Buss_Cert_Issue_Authority), with its own certificate number, issue
    date, optional expiry, remark, and uploaded certificate file.

    The legacy form's read-only "Validity" field isn't stored here — it's
    always just the linked certificate's own Buss_Cert_Validity text, so
    it's read live off that FK (RigCertSerializer.validity) rather than
    duplicated onto every certificate row."""

    rig_cert_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="rig_certs")
    buss_cert = models.ForeignKey(
        MstBussCert, db_column="buss_cert_id", on_delete=models.PROTECT, related_name="rig_certs"
    )
    buss_cert_issue_authority = models.ForeignKey(
        MstBussCertIssueAuthority,
        db_column="buss_cert_issue_auth_id",
        on_delete=models.PROTECT,
        related_name="rig_certs",
    )
    certificate_no = models.CharField(max_length=30)
    cert_date = models.DateField()
    valid_till = models.DateField(null=True, blank=True)
    remark = models.CharField(max_length=75, null=True, blank=True)
    certificate_path = models.CharField(max_length=150, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rig_cert"

    def __str__(self):
        return f"{self.rig.rig_name} — {self.buss_cert.buss_cert_name} ({self.certificate_no})"


class RigCertSchedule(models.Model):
    """QHSE → Rig Certificate Schedule. Rebuild of legacy
    eos_Buss_Cert_Schedule_Dtl — a survey scheduled against a Rig
    Certificate (Annual or Intermediate), with an optional completion date
    once it's done."""

    SCHEDULE_TYPE_CHOICES = [("A", "Annual Survey"), ("I", "Intermediate Survey")]

    rig_cert_schedule_id = models.AutoField(primary_key=True)
    rig_cert = models.ForeignKey(
        RigCert, db_column="rig_cert_id", on_delete=models.PROTECT, related_name="schedules"
    )
    scheduled_dt = models.DateField()
    schedule_type = models.CharField(max_length=1, choices=SCHEDULE_TYPE_CHOICES)
    remark = models.CharField(max_length=75, null=True, blank=True)
    completion_dt = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rig_cert_schedule"

    def __str__(self):
        return f"{self.rig_cert} — {self.get_schedule_type_display()} ({self.scheduled_dt})"


class MstActivity(models.Model):
    """QHSE → Activity master. Scoped rebuild of legacy Mst_Activity — this
    app only concerns itself with Oilfield Services rigs, so only the
    legacy activities extended to Business_System_Id_6 (Oilfield Services)
    are in scope here (see import_mst_activity.sql). The legacy "Extended
    to" business-system checkboxes themselves aren't part of this app at
    all — nothing here needs to pick which business systems an activity
    applies to, since every row already only applies to this one."""

    ACTIVITY_TYPE_CHOICES = [("I", "Inspection"), ("A", "Activity")]
    ACTIVITY_NATURE_CHOICES = [("M", "Mandatory"), ("N", "Non Mandatory")]
    ACTIVITY_LOCATION_CHOICES = [("V", "Vessel"), ("O", "Office"), ("P", "Port"), ("R", "Rig")]
    YES_NO_CHOICES = [("Y", "Yes"), ("N", "No")]

    activity_id = models.AutoField(primary_key=True)
    activity_name = models.CharField(max_length=80)
    activity_type = models.CharField(max_length=1, choices=ACTIVITY_TYPE_CHOICES)
    activity_nature = models.CharField(max_length=1, choices=ACTIVITY_NATURE_CHOICES)
    activity_location = models.CharField(max_length=1, choices=ACTIVITY_LOCATION_CHOICES)
    intimate_vessel = models.CharField(max_length=1, choices=YES_NO_CHOICES)
    activity_validity_days = models.SmallIntegerField()
    activity_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_activity"

    def __str__(self):
        return self.activity_name


class ActivityMonitor(models.Model):
    """QHSE → Activity Monitor. Rebuild of legacy eos_Activity_Monitor —
    schedules a recurring Activity (survey/inspection/etc.) against an
    optional Rig (required only when the Activity's own Location is Vessel
    or Rig; null for Office/Port activities), tracks when it's due and
    when it closed.

    original_scheduled_dt is set exactly once — the first time this row's
    scheduled_dt is ever edited after creation — and never touched again,
    matching legacy's Original_Monitor_Dt. Completion_Gap isn't stored
    (legacy computes it client-side and persists it) — it's derived live
    from scheduled_dt/completion_dt instead, same as every other derived
    value elsewhere in this app (see activity_monitor.py).

    Completing this row (setting completion_dt) can spawn a fresh sibling
    row for the next occurrence — see activity_monitor.py's update logic,
    which is where that one-time side effect actually happens; this model
    itself has no special behavior beyond the plain columns."""

    activity_monitor_id = models.AutoField(primary_key=True)
    activity = models.ForeignKey(
        MstActivity, db_column="activity_id", on_delete=models.PROTECT, related_name="monitors"
    )
    rig = models.ForeignKey(
        MstRig, db_column="rig_id", on_delete=models.PROTECT, null=True, blank=True, related_name="activity_monitors"
    )
    scheduled_dt = models.DateField()
    original_scheduled_dt = models.DateField(null=True, blank=True)
    planning_remark = models.CharField(max_length=50, null=True, blank=True)
    completion_dt = models.DateField(null=True, blank=True)
    completion_remark = models.CharField(max_length=100, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "activity_monitor"

    def __str__(self):
        rig_label = self.rig.rig_name if self.rig_id else "Office/Port"
        return f"{self.activity.activity_name} — {rig_label} ({self.scheduled_dt})"


class MisMonthlyHseReturnsHdr(models.Model):
    """QHSE → MIS Monthly HSE Return. One header per Cost Centre+Report
    Month; the six tabs on that single page (Manhours, Incidents, Meetings,
    Haz ID and Prompt Cards, HSE Inspections/Drills/Audits, Environment
    Reporting) all hang off this row. lti_free_days lives here rather than
    its own child table — legacy's MIS_Monthly_HSE_Incidents table only
    ever stores this one manually-entered value (every other Incidents-tab
    row is a live computed count against Incident, never persisted)."""

    monthly_hse_returns_hdr_id = models.AutoField(primary_key=True)
    cost_centre = models.ForeignKey(
        MstCostCentre,
        db_column="cost_centre_id",
        on_delete=models.PROTECT,
        related_name="mis_hse_returns",
    )
    # Nullable — an Office/Base-Yard Cost Centre (e.g. "Essar House -
    # Mahalaxmi") has no Rig at all, and legacy data has real headers
    # against exactly that kind of cost centre (17 of them). Cost Centre is
    # always present though, so that's the real per-month uniqueness key,
    # not Rig.
    rig = models.ForeignKey(
        MstRig, db_column="rig_id", null=True, blank=True, on_delete=models.PROTECT, related_name="mis_hse_returns"
    )
    report_no = models.CharField(max_length=20)
    report_month = models.DateField()
    lti_free_days = models.IntegerField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mis_monthly_hse_returns_hdr"
        constraints = [
            models.UniqueConstraint(
                fields=["cost_centre", "report_month"], name="uniq_mis_hse_return_cost_centre_month"
            ),
        ]

    def __str__(self):
        return f"{self.rig.rig_name} — {self.report_month:%b %Y}"


class MisMonthlyHseManhours(models.Model):
    monthly_hse_manhours_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(
        MisMonthlyHseReturnsHdr, db_column="monthly_hse_returns_hdr_id", on_delete=models.CASCADE, related_name="manhours"
    )
    party = models.ForeignKey(MstHseManhoursParty, db_column="hse_manhours_party_id", on_delete=models.PROTECT)
    no_of_personnel = models.IntegerField(null=True, blank=True)
    hours_worked = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mis_monthly_hse_manhours"
        constraints = [
            models.UniqueConstraint(fields=["hdr", "party"], name="uniq_mis_hse_manhours_hdr_party"),
        ]


class MisMonthlyHseMeetings(models.Model):
    monthly_hse_meeting_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(
        MisMonthlyHseReturnsHdr, db_column="monthly_hse_returns_hdr_id", on_delete=models.CASCADE, related_name="meetings"
    )
    meeting = models.ForeignKey(MstHseMeeting, db_column="hse_meeting_id", on_delete=models.PROTECT)
    total_meetings = models.IntegerField(null=True, blank=True)
    total_seros_employees = models.IntegerField(null=True, blank=True)
    total_contractors = models.IntegerField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mis_monthly_hse_meetings"
        constraints = [
            models.UniqueConstraint(fields=["hdr", "meeting"], name="uniq_mis_hse_meetings_hdr_meeting"),
        ]


class MisMonthlyHseActivities(models.Model):
    monthly_hse_activity_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(
        MisMonthlyHseReturnsHdr,
        db_column="monthly_hse_returns_hdr_id",
        on_delete=models.CASCADE,
        related_name="hse_activities",
    )
    activity = models.ForeignKey(MstHseActivity, db_column="hse_activity_id", on_delete=models.PROTECT)
    total_activities = models.IntegerField(null=True, blank=True)
    seros_emp_count = models.IntegerField(null=True, blank=True)
    contractor_count = models.IntegerField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mis_monthly_hse_activities"
        constraints = [
            models.UniqueConstraint(fields=["hdr", "activity"], name="uniq_mis_hse_activities_hdr_activity"),
        ]


class MisMonthlyHseEnvironment(models.Model):
    monthly_hse_environment_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(
        MisMonthlyHseReturnsHdr,
        db_column="monthly_hse_returns_hdr_id",
        on_delete=models.CASCADE,
        related_name="environment_rows",
    )
    consumable = models.ForeignKey(MstHseConsumable, db_column="hse_consumable_id", on_delete=models.PROTECT)
    total_quantity = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    remarks = models.CharField(max_length=200, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mis_monthly_hse_environment"
        constraints = [
            models.UniqueConstraint(fields=["hdr", "consumable"], name="uniq_mis_hse_environment_hdr_consumable"),
        ]


HSE_DRILL_FREQUENCY_CHOICES = [
    ("W", "Weekly"),
    ("M", "Monthly"),
    ("Q", "Quarterly"),
    ("B", "Bi-Annually"),
    ("A", "Annually"),
]


class MstHseDrill(models.Model):
    """QHSE → HSE Drills/Exercises' Type of Drill/Training lookup.
    rig_type scopes a drill to Offshore-only or Onshore-only rigs (null =
    every rig type) — legacy's own page special-cased this to a single
    hardcoded rig id instead of reading the rig's actual type; this build
    reads MstRig.rig_type instead, which generalizes correctly to every
    rig rather than just the one legacy happened to hardcode."""

    hse_drill_id = models.AutoField(primary_key=True)
    hse_drill_name = models.CharField(max_length=100)
    hse_drill_frequency = models.CharField(max_length=1, choices=HSE_DRILL_FREQUENCY_CHOICES)
    rig_type = models.ForeignKey(
        MstRigType, db_column="rig_type_id", null=True, blank=True, on_delete=models.PROTECT, related_name="hse_drills"
    )
    hse_drill_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_hse_drill"

    def __str__(self):
        return self.hse_drill_name


class HseDrillRecordHdr(models.Model):
    """QHSE → HSE Drills/Exercises. Rebuild of legacy
    frmHSE_Drill_Record_Hdr — one record per drill/exercise run on a rig.
    drill_record_no is server-generated on create, legacy format
    "{Rig short name}/{Sr. No. rigwise}/{Calendar year}" (see
    hse_drill_record.py) — never user-entered, same as Hazard ID Card's
    own card number.

    The *_duration fields (initial_response_time, fire_team_*_duration,
    snr_team_duration, drill_muster, abandon_muster_offshore,
    total_time_of_drill) are legacy's packed MM.SS format, not true
    decimal minutes — e.g. 13.00 means 13 min 0 sec, not 13 fractional
    minutes. The fractional part must be a valid seconds value (00-59),
    enforced in hse_drill_record.py, matching legacy's own
    checkDecimal_And_Sec client-side rule.

    Child tables (Event/Observation/Improvement/Corrective Action/Photo
    Upload) are the HseDrillRecord* models below."""

    drill_record_hdr_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="hse_drill_records")
    drill_record_sr_no = models.IntegerField()
    drill_record_no = models.CharField(max_length=20)
    drill_dt = models.DateTimeField()
    drill_location = models.CharField(max_length=20)
    hse_drill_1 = models.ForeignKey(
        MstHseDrill, db_column="hse_drill_id_1", on_delete=models.PROTECT, related_name="drill_records_as_1"
    )
    hse_drill_2 = models.ForeignKey(
        MstHseDrill,
        db_column="hse_drill_id_2",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="drill_records_as_2",
    )
    head_count = models.IntegerField()
    initiated_by_fs_emp_1 = models.ForeignKey(
        "MstFsEmployee", db_column="initiated_by_fs_emp_id_1", on_delete=models.PROTECT, related_name="drills_initiated_as_1"
    )
    initiated_by_fs_emp_2 = models.ForeignKey(
        "MstFsEmployee",
        db_column="initiated_by_fs_emp_id_2",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="drills_initiated_as_2",
    )
    initial_response_time = models.DecimalField(max_digits=4, decimal_places=2)
    no_of_participants = models.IntegerField()
    control_room_on_shore = models.CharField(max_length=1)
    fire_team_1_size = models.IntegerField(null=True, blank=True)
    fire_team_1_duration = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    fire_team_2_size = models.IntegerField(null=True, blank=True)
    fire_team_2_duration = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    stretcher_team_size = models.IntegerField(null=True, blank=True)
    maintenance_team_size = models.IntegerField(null=True, blank=True)
    snr_team_size = models.IntegerField(null=True, blank=True)
    snr_team_duration = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    drill_muster = models.DecimalField(max_digits=4, decimal_places=2)
    abandon_muster_offshore = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)
    total_time_of_drill = models.DecimalField(max_digits=4, decimal_places=2)
    approved_by_oim_fs_emp = models.ForeignKey(
        "MstFsEmployee", db_column="approved_by_oim_fs_emp_id", on_delete=models.PROTECT, related_name="drills_approved"
    )
    approved_by_companyman = models.CharField(max_length=20, null=True, blank=True)
    revision_value = models.IntegerField(default=0)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_drill_record_hdr"
        constraints = [
            models.UniqueConstraint(fields=["rig", "drill_record_sr_no"], name="uniq_hse_drill_record_rig_sr_no"),
        ]

    def __str__(self):
        return self.drill_record_no


class HseDrillRecordEvent(models.Model):
    """A timestamped event during a drill — one row per Time/Event line on
    the legacy printable report's Event table. CASCADE on the header
    matches legacy's own explicit multi-table delete in
    Prc_HSE_Drill_Record_Hdr's Delete branch."""

    drill_rec_event_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseDrillRecordHdr, db_column="drill_record_hdr_id", on_delete=models.CASCADE, related_name="events")
    drill_rec_event_time = models.DateTimeField()
    drill_rec_event_desc = models.CharField(max_length=200, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_drill_record_event"
        ordering = ["drill_rec_event_time"]


class HseDrillRecordObservation(models.Model):
    drill_rec_observation_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseDrillRecordHdr, db_column="drill_record_hdr_id", on_delete=models.CASCADE, related_name="observations")
    drill_rec_observation_desc = models.CharField(max_length=200, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_drill_record_observation"


class HseDrillRecordImprovement(models.Model):
    drill_rec_improvement_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseDrillRecordHdr, db_column="drill_record_hdr_id", on_delete=models.CASCADE, related_name="improvements")
    drill_rec_improvement_desc = models.CharField(max_length=200, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_drill_record_improvement"


class HseDrillRecordCorrectiveAction(models.Model):
    drill_rec_corrective_action_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseDrillRecordHdr, db_column="drill_record_hdr_id", on_delete=models.CASCADE, related_name="corrective_actions")
    drill_rec_corrective_action_desc = models.CharField(max_length=200, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_drill_record_corrective_action"


class HseDrillRecordPhotoUpload(models.Model):
    """drill_rec_photo_upload_path is migrated as a historical path string
    only — the actual image files lived on the legacy IIS file server
    (paths like /Images/HSE_Drills_Photos/1.jpg), which isn't available
    here, so these paths won't resolve to a real image in this app."""

    drill_rec_photo_upload_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseDrillRecordHdr, db_column="drill_record_hdr_id", on_delete=models.CASCADE, related_name="photo_uploads")
    drill_rec_photo_upload_path = models.CharField(max_length=50)
    drill_rec_photo_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_drill_record_photo_upload"


class HseWeeklyDrillHdr(models.Model):
    """QHSE → HSE Weekly Drill header — one row per rig per week of a
    year. Rebuild of legacy frmHSE_Weekly_Drill_Hdr (eos.HSE_Weekly_Drill_Hdr).
    drill_year is legacy's date-typed year, always 01/01/<year>. drill_week
    defaults to the rig's last week that year + 1 (1 if none), but stays
    editable, matching legacy. No header Update exists in legacy — the
    detail rows depend on it."""

    hse_weekly_drill_hdr_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="hse_weekly_drills")
    drill_year = models.DateField()
    drill_week = models.PositiveSmallIntegerField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_weekly_drill_hdr"
        constraints = [models.UniqueConstraint(fields=["rig", "drill_year", "drill_week"], name="uq_hse_weekly_drill_rig_year_week")]


class HseWeeklyDrillDtl(models.Model):
    """One drill carried out in a weekly drill header's week. CASCADE on the
    header — legacy's header Delete removes its detail rows too.
    drill_last_conducted_dt is typed by the user only the first time that
    rig records that drill; afterwards it's read off the rig's previous
    entry for it (see hse_weekly_drill.py)."""

    hse_weekly_drill_dtl_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseWeeklyDrillHdr, db_column="hse_weekly_drill_hdr_id", on_delete=models.CASCADE, related_name="dtls")
    hse_drill = models.ForeignKey(MstHseDrill, db_column="hse_drill_id", on_delete=models.PROTECT, related_name="weekly_drill_dtls")
    drill_conducted_dt = models.DateField()
    drill_last_conducted_dt = models.DateField(null=True, blank=True)
    remarks = models.CharField(max_length=150, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_weekly_drill_dtl"
        constraints = [models.UniqueConstraint(fields=["hdr", "hse_drill"], name="uq_hse_weekly_drill_dtl_hdr_drill")]


class LeadingIndicatorsHdr(models.Model):
    """QHSE → HSE - Leading Indicators header (legacy eos.Leading_Indicators_Hdr):
    one report per rig per period, with its own free-text Report No., unique
    within this table. See core/hse_leading_indicators.py."""

    leading_indicator_id = models.AutoField(primary_key=True)
    company = models.ForeignKey(MstCompany, db_column="company_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="+")
    report_no = models.CharField(max_length=12, unique=True)
    period = models.DateField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "leading_indicators_hdr"


class LeadingIndicatorsDtl(models.Model):
    """One workgroup / indicator type / subtype row of a Leading Indicators
    report (legacy eos.Leading_Indicators_Dtl). Rows are created once, when
    the header is added, from the Workgroup→Indicator Type mapping and
    subtypes — later master changes don't touch existing reports."""

    leading_indicator_dtl_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(LeadingIndicatorsHdr, db_column="leading_indicator_id", on_delete=models.CASCADE, related_name="dtls")
    workgroup = models.ForeignKey(MstWorkgroup, db_column="workgroup_id", on_delete=models.PROTECT, related_name="+")
    indicator_type = models.ForeignKey(MstIndicatorType, db_column="indicator_type_id", on_delete=models.PROTECT, related_name="+")
    indicator_subtype = models.ForeignKey(
        MstIndicatorSubtype, db_column="indicator_subtype_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    total_sessions = models.PositiveIntegerField(default=0)
    no_of_persons = models.PositiveIntegerField(default=0)
    total_duration = models.PositiveIntegerField(default=0)
    duration_type = models.CharField(max_length=1, null=True, blank=True)  # H = Hrs, W = Wks
    active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "leading_indicators_dtl"


class LaggingIndicatorsHdr(models.Model):
    """QHSE → HSE - Lagging Indicators header (legacy eos.Lagging_Indicators_Hdr):
    one report per rig per period, with its own free-text Report No., unique
    within this table. See core/hse_lagging_indicators.py."""

    lagging_indicator_id = models.AutoField(primary_key=True)
    company = models.ForeignKey(MstCompany, db_column="company_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="+")
    report_no = models.CharField(max_length=12, unique=True)
    period = models.DateField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "lagging_indicators_hdr"


class LaggingIndicatorsDtl(models.Model):
    """One workgroup / indicator type / subtype row of a Lagging Indicators
    report (legacy eos.Lagging_Indicators_Dtl) — a single Total Count per
    row. Rows are created once, when the header is added."""

    lagging_indicator_dtl_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(LaggingIndicatorsHdr, db_column="lagging_indicator_id", on_delete=models.CASCADE, related_name="dtls")
    workgroup = models.ForeignKey(MstWorkgroup, db_column="workgroup_id", on_delete=models.PROTECT, related_name="+")
    indicator_type = models.ForeignKey(MstIndicatorType, db_column="indicator_type_id", on_delete=models.PROTECT, related_name="+")
    indicator_subtype = models.ForeignKey(
        MstIndicatorSubtype, db_column="indicator_subtype_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    total_count = models.PositiveIntegerField(default=0)
    active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "lagging_indicators_dtl"


class FsCatgToRankMapping(models.Model):
    """Which ranks belong to which FS category (legacy Fs_Catg_To_Rank_Mapping).
    Reference data only — it feeds the Training Group rank picker, and has no
    screen of its own. Copied as-is, so rank 127 repeats many times under
    categories 4 and 5; readers should use distinct ranks."""

    fs_catg_to_rank_mapping_id = models.AutoField(primary_key=True)
    fs_category = models.ForeignKey(MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="rank_mappings")
    vessel_dept = models.ForeignKey(MstVesselDept, db_column="vessel_dept_id", on_delete=models.PROTECT, related_name="+")
    rank = models.ForeignKey(MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="category_mappings")
    rank_order = models.PositiveSmallIntegerField(null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "fs_catg_to_rank_mapping"


class HseTrainingGroupHdr(models.Model):
    """QHSE → Training Group header (legacy HSE_Training_Group_Hdr). The name
    is set once at creation; afterwards only Active changes, and switching a
    group off switches all its ranks off."""

    training_group_hdr_id = models.AutoField(primary_key=True)
    training_group_hdr_name = models.CharField(max_length=30)
    training_group_hdr_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_training_group_hdr"

    def __str__(self):
        return self.training_group_hdr_name


class HseTrainingGroupDtl(models.Model):
    """One rank in a training group, with whether training is mandatory for
    it. CASCADE on the header — deleting a group removes its ranks. Legacy
    data carries repeated ranks within a group and one blank mandatory flag;
    both are kept as imported."""

    training_group_dtl_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseTrainingGroupHdr, db_column="training_group_hdr_id", on_delete=models.CASCADE, related_name="dtls")
    fs_category = models.ForeignKey(MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="+")
    rank = models.ForeignKey(MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="training_group_dtls")
    mandatory_training = models.CharField(max_length=1, blank=True, default="")
    training_group_dtl_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_training_group_dtl"


class HseTrainingOrgHdr(models.Model):
    """QHSE → Training Org (legacy HSE_Training_Org_Hdr): an organisation that
    delivers training, with its contacts. Name and Location are set when it is
    created and never change; country follows from the location. The legacy
    Training Log refers to these rows by id, so imported ids are kept."""

    training_org_hdr_id = models.AutoField(primary_key=True)
    training_org_name = models.CharField(max_length=75)
    training_org_address = models.CharField(max_length=100)
    location = models.ForeignKey(MstLocation, db_column="location_id", on_delete=models.PROTECT, related_name="training_orgs")
    country = models.ForeignKey(MstCountry, db_column="country_id", on_delete=models.PROTECT, related_name="training_orgs")
    contact_person_1 = models.CharField(max_length=50, null=True, blank=True)
    tel_no_1 = models.CharField(max_length=15, null=True, blank=True)
    contact_person_2 = models.CharField(max_length=50, null=True, blank=True)
    tel_no_2 = models.CharField(max_length=15, null=True, blank=True)
    training_org_email = models.CharField(max_length=30, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_training_org_hdr"

    def __str__(self):
        return self.training_org_name


class HseTrainingOrgDtl(models.Model):
    """A trainer of a training org. CASCADE on the org — deleting an org
    removes its trainers."""

    training_org_dtl_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseTrainingOrgHdr, db_column="training_org_hdr_id", on_delete=models.CASCADE, related_name="dtls")
    trainer_fname = models.CharField(max_length=25)
    trainer_mname = models.CharField(max_length=25, null=True, blank=True)
    trainer_lname = models.CharField(max_length=25)
    trainer_qualification = models.CharField(max_length=50, null=True, blank=True)
    trainer_mobile_no = models.CharField(max_length=15, null=True, blank=True)
    trainer_email_id = models.CharField(max_length=50, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_training_org_dtl"


class CertToRankMapping(models.Model):
    """Which ranks a training certificate applies to (legacy
    Cert_To_Rank_Mapping), per FS category, with an Active flag. Candidate
    ranks come from the training groups, but once saved the row is just
    certificate + category + rank. Legacy repeats rank 127 under two
    certificates; those rows were imported untouched."""

    cert_to_rank_mapping_id = models.AutoField(primary_key=True)
    cert = models.ForeignKey(MstCert, db_column="cert_id", on_delete=models.PROTECT, related_name="rank_mappings")
    fs_category = models.ForeignKey(MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="+")
    rank = models.ForeignKey(MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="cert_mappings")
    cert_to_rank_mapping_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cert_to_rank_mapping"


class MstFsEmployee(models.Model):
    """FS (field staff) employee master — legacy Mst_Fs_Employee, the
    rig-going staff. Kept under their legacy ids (these are NOT the same
    people as the legacy employee list at the same id). The whole legacy row is carried,
    including the identity and travel-document numbers, so it is as sensitive
    as the HR record it came from — who can open it is controlled through
    User Rights. New people get the next id."""

    fs_emp_id = models.AutoField(primary_key=True)
    fs_emp_fname = models.CharField(max_length=30, null=True, blank=True)
    fs_emp_mname = models.CharField(max_length=30, null=True, blank=True)
    fs_emp_lname = models.CharField(max_length=30)
    permanent_addr = models.CharField(max_length=100)
    mailing_addr = models.CharField(max_length=100, null=True, blank=True)
    emergency_addr = models.CharField(max_length=100, null=True, blank=True)
    fs_emp_tel_no = models.CharField(max_length=25, null=True, blank=True)
    fs_emp_mobile_no = models.CharField(max_length=25, null=True, blank=True)
    fs_emp_email_pers = models.CharField(max_length=50, null=True, blank=True)
    fs_emp_email_official = models.CharField(max_length=50, null=True, blank=True)
    gender = models.CharField(max_length=1)
    blood_group = models.CharField(max_length=5, null=True, blank=True)
    fs_emp_dob = models.DateField()
    fs_emp_pob = models.CharField(max_length=20, null=True, blank=True)
    marital_status = models.CharField(max_length=10, null=True, blank=True)
    marriage_dt = models.DateField(null=True, blank=True)
    nationality = models.ForeignKey(MstCountry, db_column="nationality_id", on_delete=models.PROTECT, related_name="+")
    home_town = models.ForeignKey(MstLocation, db_column="home_town_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    domicile_state = models.ForeignKey(MstCountryState, db_column="domicile_state_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    religion = models.CharField(max_length=20, null=True, blank=True)
    qualification = models.ForeignKey(MstQualification, db_column="qualification_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    pan_no = models.CharField(max_length=10, null=True, blank=True)
    aadhaar_no = models.CharField(max_length=12, null=True, blank=True)
    area_of_interest = models.CharField(max_length=15, null=True, blank=True)
    # H_S highly skilled, S skilled, S_S semi skilled, U_S unskilled (legacy Skill_Category; entered when the employee is made)
    skill_category = models.CharField(max_length=5, null=True, blank=True)
    fs_emp_photo_path = models.CharField(max_length=65, null=True, blank=True)
    pp_no = models.CharField(max_length=15, null=True, blank=True)
    pp_dt = models.DateField(null=True, blank=True)
    pp_country = models.ForeignKey(MstCountry, db_column="pp_country_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    pin_code = models.CharField(max_length=10, null=True, blank=True)
    pp_place = models.ForeignKey(MstLocation, db_column="pp_place_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    pp_valid_till = models.DateField(null=True, blank=True)
    pp_ecnr = models.CharField(max_length=1, null=True, blank=True)
    pp_name = models.CharField(max_length=60, null=True, blank=True)
    cdc_no = models.CharField(max_length=15, null=True, blank=True)
    cdc_dt = models.DateField(null=True, blank=True)
    cdc_country = models.ForeignKey(MstCountry, db_column="cdc_country_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    cdc_place = models.ForeignKey(MstLocation, db_column="cdc_place_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    cdc_valid_till = models.DateField(null=True, blank=True)
    fs_emp_staff_id = models.IntegerField(null=True, blank=True)
    fs_emp_doj = models.DateField()
    hire_dt = models.DateField()
    fs_category = models.ForeignKey(MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="+")
    rank = models.ForeignKey(MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="+")
    rank_to_grade_id = models.IntegerField(null=True, blank=True)  # empty in every legacy row
    emp_type = models.ForeignKey(MstEmpType, db_column="emp_type_id", on_delete=models.PROTECT, related_name="+")
    rig = models.ForeignKey(MstRig, db_column="rig_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    dms_path_resume = models.CharField(max_length=200, null=True, blank=True)
    key_personnel = models.CharField(max_length=1, null=True, blank=True)
    vfd_rig_exp = models.CharField(max_length=1, null=True, blank=True)
    scr_rig_exp = models.CharField(max_length=1, null=True, blank=True)
    hpht_exp = models.CharField(max_length=1, null=True, blank=True)
    erd_exp = models.CharField(max_length=1, null=True, blank=True)
    nov_exp = models.CharField(max_length=1, null=True, blank=True)
    canrig_exp = models.CharField(max_length=1, null=True, blank=True)
    fs_emp_dol = models.DateField(null=True, blank=True)
    off_hire_dt = models.DateField(null=True, blank=True)
    fs_emp_temporary = models.CharField(max_length=1, null=True, blank=True)
    fs_emp_active = models.CharField(max_length=1)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_fs_employee"

    def __str__(self):
        return " ".join(p for p in (self.fs_emp_fname, self.fs_emp_mname, self.fs_emp_lname) if p)


class FsEmpCurStatus(models.Model):
    """Where each field-staff member stands right now (legacy
    Fs_Emp_Cur_Status): current rank, category, type, service, rig, crew
    shift and the dates attached to them. One row per person."""

    fs_emp = models.OneToOneField(MstFsEmployee, db_column="fs_emp_id", primary_key=True, on_delete=models.CASCADE, related_name="cur_status")
    fs_category = models.ForeignKey(MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="+")
    rank = models.ForeignKey(MstRank, db_column="rank_id", on_delete=models.PROTECT, related_name="+")
    emp_type = models.ForeignKey(MstEmpType, db_column="emp_type_id", on_delete=models.PROTECT, related_name="+")
    serv_type = models.ForeignKey(MstServType, db_column="serv_type_id", on_delete=models.PROTECT, related_name="+")
    serv_subtype = models.ForeignKey(MstServSubtype, db_column="serv_subtype_id", on_delete=models.PROTECT, related_name="+")
    serv_subtype_from = models.DateField()
    appx_end_dt = models.DateField(null=True, blank=True)
    rig = models.ForeignKey(MstRig, db_column="rig_id", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    crew_shift = models.CharField(max_length=1, null=True, blank=True)
    cur_rank_from = models.DateField()
    wage_process_dt = models.DateField()
    fs_emp_active = models.CharField(max_length=1)
    fs_emp_dol = models.DateField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateField(null=True, blank=True)

    class Meta:
        db_table = "fs_emp_cur_status"


class HseTrainingLogHdr(models.Model):
    """QHSE → Training Log header (legacy HSE_Training_Log_Hdr): one training
    session at a rig — which course, when, where, who ran it. The rig is fixed
    once the log is saved."""

    TRAINING_TYPES = [("Internal", "Internal"), ("External", "External")]

    training_log_hdr_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="training_logs")
    cert = models.ForeignKey(MstCert, db_column="cert_id", on_delete=models.PROTECT, related_name="training_logs")
    training_location = models.CharField(max_length=50)
    training_dt = models.DateField()
    training_type = models.CharField(max_length=8, choices=TRAINING_TYPES)
    course_duration = models.PositiveSmallIntegerField()  # days
    training_org = models.ForeignKey(HseTrainingOrgHdr, db_column="training_org_hdr_id", on_delete=models.PROTECT, related_name="training_logs")
    training_org_dtl = models.ForeignKey(HseTrainingOrgDtl, db_column="training_org_dtl_id", on_delete=models.PROTECT, related_name="training_logs")
    assessment_conducted = models.CharField(max_length=1)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_training_log_hdr"


class HseTrainingLogDtl(models.Model):
    """One trainee on a training log. Staff of the rig's own company are
    picked from the FS employee roster and their details copied in; everyone
    else is typed. Once saved only the certificate details change. CASCADE on
    the log — deleting a log removes its trainees."""

    training_log_dtl_id = models.AutoField(primary_key=True)
    hdr = models.ForeignKey(HseTrainingLogHdr, db_column="training_log_hdr_id", on_delete=models.CASCADE, related_name="dtls")
    training_party = models.CharField(max_length=15)
    fs_emp = models.ForeignKey(MstFsEmployee, db_column="fs_emp_id", null=True, blank=True, on_delete=models.PROTECT, related_name="training_logs")
    trainee_fname = models.CharField(max_length=20)
    trainee_mname = models.CharField(max_length=20, null=True, blank=True)
    trainee_lname = models.CharField(max_length=25)
    fs_category = models.ForeignKey(MstFsCategory, db_column="fs_category_id", on_delete=models.PROTECT, related_name="+")
    trainee_designation = models.CharField(max_length=35)
    trainee_department = models.CharField(max_length=50)
    company_name = models.CharField(max_length=75)
    certificate_issued = models.CharField(max_length=1)
    certificate_no = models.CharField(max_length=25, null=True, blank=True)
    certificate_dt = models.DateField(null=True, blank=True)
    cert_valid_upto = models.DateField(null=True, blank=True)
    certificate_path = models.CharField(max_length=150, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "hse_training_log_dtl"


class Notice(models.Model):
    """A notice for the home page banner. Posted from Admin > Notice Board by anyone holding that page's rights, shown
    to every signed-in user between starts_at and ends_at (naive IST like every other datetime here). The end is
    required, so a notice can never sit there for ever."""

    KIND_CHOICES = [("I", "Info"), ("A", "Important"), ("S", "Safety"), ("C", "Celebration"), ("N", "What's new")]

    notice_id = models.AutoField(primary_key=True)
    title = models.CharField(max_length=80)
    message = models.CharField(max_length=300)
    kind = models.CharField(max_length=1, choices=KIND_CHOICES, default="I")
    link_label = models.CharField(max_length=30, null=True, blank=True)
    link_url = models.CharField(max_length=300, null=True, blank=True)
    is_pinned = models.CharField(max_length=1, default="N")
    is_published = models.CharField(max_length=1, default="Y")  # N = a draft: saved, never shown
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    # Who posted it, as text. cr_user_id cannot say: a Django superuser has no user profile, and the shared create code
    # then stamps user 1, which would show as someone else.
    posted_by_name = models.CharField(max_length=60, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notice_board"

    def __str__(self):
        return self.title


class NoticeAudience(models.Model):
    """Who a notice is for. A notice with no rows here is for everyone; with rows, a person gets it when they match ANY row:
    aud_type U = one user (ref_value is the user id), R = users mapped to a rig right now (rig id), P = users who hold a page's View right (menu key)."""

    TYPE_CHOICES = [("U", "User"), ("R", "Rig"), ("P", "Page right")]

    notice_audience_id = models.AutoField(primary_key=True)
    notice = models.ForeignKey(Notice, db_column="notice_id", on_delete=models.CASCADE, related_name="audience_rows")
    aud_type = models.CharField(max_length=1, choices=TYPE_CHOICES)
    ref_value = models.CharField(max_length=60)

    class Meta:
        db_table = "notice_audience"
        unique_together = [("notice", "aud_type", "ref_value")]


class UserBirthdayGreeting(models.Model):
    """Which people have already been shown the birthday celebration, and for which year: one row per person per year, so it plays once on the
    birthday and never again that year, on any device. The unique pair is what makes two sign-ins at the same moment show it only once."""

    greeting_id = models.AutoField(primary_key=True)
    user_id = models.IntegerField(db_index=True)  # Mst_User.user_id
    greeting_year = models.IntegerField()
    shown_at = models.DateTimeField()

    class Meta:
        db_table = "user_birthday_greeting"
        unique_together = [("user_id", "greeting_year")]


class BannerEvent(models.Model):
    """A custom look for the home page banner on chosen days (Admin > Banner Events). `design` is a small JSON document
    (colours, words, layout, pattern, contour lines) validated by core/banner_events.py and drawn by the frontend; it is
    never HTML. Dates are inclusive and naive IST like everything else; repeat_yearly makes it return every year."""

    event_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=80)
    starts_on = models.DateField()
    ends_on = models.DateField()
    repeat_yearly = models.CharField(max_length=1, default="N")
    priority = models.IntegerField(default=0)  # the higher one wins when two events cover the same day
    is_published = models.CharField(max_length=1, default="Y")  # N = a draft: saved, never shown to everyone
    design = PortableJSONField(default=dict)
    posted_by_name = models.CharField(max_length=60, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "banner_event"

    def __str__(self):
        return self.name



class BannerAsset(models.Model):
    """A picture an administrator uploaded for the home banner (Admin > Banner Events). The file is re-encoded on upload (JPG or PNG,
    metadata removed, at most 1600 px on the longest side, at most 400 KB), so what is stored is never the file the person sent. It is
    named by its own checksum, so the same picture uploaded twice is one row. `thumb_data` is an extremely small preview (a data
    address) for the editor's library. Pictures are shared by every event; a design refers to one by `asset_id` on a picture layer.
    `is_builtin` marks the Seros logos that come with the application: they cannot be deleted."""

    asset_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=80)
    file_path = models.CharField(max_length=120, unique=True)  # under MEDIA_ROOT: banner_assets/<checksum>.<png|jpg>
    kind = models.CharField(max_length=3)  # png or jpg
    has_alpha = models.CharField(max_length=1, default="N")  # Y = it has see-through parts
    width = models.IntegerField()
    height = models.IntegerField()
    size_bytes = models.IntegerField()
    sha256 = models.CharField(max_length=64, unique=True)
    thumb_data = models.TextField(blank=True, default="")
    is_builtin = models.CharField(max_length=1, default="N")
    posted_by_name = models.CharField(max_length=60, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()

    class Meta:
        db_table = "banner_asset"

    def __str__(self):
        return self.name


# ── Scheduled mails: the Birthday Mailer and the overview of every automatic mail ────────────


class BirthdayPerson(models.Model):
    """Someone on the Birthday Mailer's own list (Admin > Birthday Mailer). Deliberately NOT tied to the users table and with no email address:
    the mail goes to the people listed on the alert (see core/birthday_mailer.py), never to the celebrant. Active until the leaving date
    (the last day; blank = active). Day and month are required, the year is optional (not needed to send, kept if given). There is no uniqueness rule: two
    rows with the same name and birthday are two people and get two mails."""

    person_id = models.AutoField(primary_key=True)
    full_name = models.CharField(max_length=100)
    display_name = models.CharField(max_length=100, null=True, blank=True)  # shown on the card; blank = the full name
    birth_month = models.SmallIntegerField()
    birth_day = models.SmallIntegerField()
    birth_year = models.IntegerField(null=True, blank=True)
    leaving_date = models.DateField(null=True, blank=True)  # blank = still here; the leaving date is the last day the person gets a card
    source = models.CharField(max_length=10, default="manual")  # manual or excel
    upload_batch = models.CharField(max_length=36, blank=True, default="")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "birthday_person"

    @property
    def shown_name(self):
        return (self.display_name or "").strip() or self.full_name.strip()

    def __str__(self):
        return self.shown_name


class BirthdayTemplate(models.Model):
    """A picture (PNG or JPG) the birthday mail is built from. The person's name is drawn into the box marked on it. Several can be active: each
    mail uses the one used longest ago (so they take turns). The box and the text settings are what the editor on the Birthday Mailer page saves;
    positions are fractions of the picture (0 to 1) so they hold at any size."""

    template_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=80)
    file_path = models.CharField(max_length=120)  # under MEDIA_ROOT: birthday_templates/<id>_<n>.png
    width = models.IntegerField()
    height = models.IntegerField()
    box_x = models.FloatField(default=0.1)
    box_y = models.FloatField(default=0.4)
    box_w = models.FloatField(default=0.8)
    box_h = models.FloatField(default=0.2)
    font = models.CharField(max_length=20, default="poppins")
    color = models.CharField(max_length=7, default="#ffffff")
    size_max = models.IntegerField(default=96)  # in pixels of the picture; the name is shrunk to fit the box
    size_min = models.IntegerField(default=28)
    align_h = models.CharField(max_length=6, default="center")  # left, center, right
    align_v = models.CharField(max_length=6, default="middle")  # top, middle, bottom
    text_case = models.CharField(max_length=6, default="title")  # asis, upper, title
    is_active = models.CharField(max_length=1, default="Y")
    last_used_at = models.DateTimeField(null=True, blank=True)
    times_used = models.IntegerField(default=0)
    thumb_data = models.TextField(blank=True, default="")  # a small low-resolution copy (a data address, about 10 KB) for the list; the editor loads the real picture
    posted_by_name = models.CharField(max_length=60, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "birthday_template"

    def __str__(self):
        return self.name


class SchedJob(models.Model):
    """One kind of automatic mail the scheduler looks after (the birthday mailer today; others later). The row only carries the on/off switch and
    the last run; what the job does lives in code (core/scheduler.py)."""

    job_id = models.AutoField(primary_key=True)
    job_key = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    enabled = models.CharField(max_length=1, default="Y")  # N = paused: nothing is planned or sent
    last_run_at = models.DateTimeField(null=True, blank=True)
    last_run_note = models.CharField(max_length=300, blank=True, default="")
    last_error_mail_at = models.DateTimeField(null=True, blank=True)  # when the error mail for a failed hourly run was last sent (at most once a day)

    class Meta:
        db_table = "sched_job"

    def __str__(self):
        return self.name


class AlertSenderDtl(models.Model):
    """The mail account one alert is sent from (Masters > Alert Senders): server, port, security, user name, password and the From address. The legacy
    system kept this per alert too (Alert_Sender_Dtl). The password is stored encrypted (core/secret_box.py, "enc1:...") and is never shown again, never
    written to the audit trail. An alert with no active row here is sent from the account in the environment (BIRTHDAY_EMAIL_*), then the default
    account, exactly as before this table existed. At most one active row per alert."""

    SECURITY_CHOICES = [("N", "None"), ("T", "STARTTLS"), ("S", "SSL")]

    alert_sender_dtl_id = models.AutoField(primary_key=True)
    alert = models.ForeignKey(MailAlertDtl, db_column="alert_id", on_delete=models.PROTECT, related_name="senders")
    mail_host = models.CharField(max_length=100)
    mail_port = models.IntegerField(default=25)
    mail_security = models.CharField(max_length=1, choices=SECURITY_CHOICES, default="N")
    mail_user_name = models.CharField(max_length=100, blank=True, default="")
    password = models.CharField(max_length=400, blank=True, default="")
    from_address = models.CharField(max_length=150)
    # The sender name recipients see ("Human Resource – Seros <hr@seros.co.in>"). Blank = the mail shows only the From address.
    display_name = models.CharField(max_length=125, blank=True, default="")
    is_active = models.CharField(max_length=1, default="Y")
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "alert_sender_dtl"

    def __str__(self):
        return f"{self.alert_id}: {self.from_address} via {self.mail_host}"


class HolidayEvent(models.Model):
    """A festival or holiday mail (Admin > Holiday Mailer): a finished picture that goes to the people on the "Holiday Events" alert on the date set
    here. No name is drawn on it. `send_on` is the first day, `send_days` how many days in a row it goes out (1 = that day only), `repeat_yearly`
    makes a fixed date (1 January, 26 January) come back every year. The subject is this event's own; the alert's subject is only the fallback."""

    event_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=80)
    subject = models.CharField(max_length=200, blank=True, default="")
    send_on = models.DateField()
    send_days = models.IntegerField(default=1)
    repeat_yearly = models.CharField(max_length=1, default="N")
    file_path = models.CharField(max_length=120)  # under MEDIA_ROOT: holiday_images/<id>_<n>.png
    width = models.IntegerField(default=0)
    height = models.IntegerField(default=0)
    thumb_data = models.TextField(blank=True, default="")
    is_active = models.CharField(max_length=1, default="Y")
    note = models.CharField(max_length=200, blank=True, default="")
    posted_by_name = models.CharField(max_length=60, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "holiday_event"

    def __str__(self):
        return self.name


class SchedItem(models.Model):
    """One mail the scheduler has planned, sent, skipped or failed to send. Rows are planned for today and the next 7 days; a row is never planned
    twice for the same job, subject and day. The email itself is in the Email Log (email_log_id)."""

    item_id = models.AutoField(primary_key=True)
    job_key = models.CharField(max_length=40, db_index=True)
    subject_key = models.CharField(max_length=60)  # what the mail is about: the birthday person's id
    label = models.CharField(max_length=200)  # shown on the overview, e.g. the person's name
    send_date = models.DateField(db_index=True)
    due_at = models.DateTimeField()
    status = models.CharField(max_length=10, default="planned")  # planned, sending, sent, failed, skipped, missed, cancelled
    attempts = models.IntegerField(default=0)
    last_attempt_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default="")
    smtp_used = models.CharField(max_length=10, blank=True, default="")  # designated or default
    email_log_id = models.IntegerField(null=True, blank=True)
    template_id = models.IntegerField(null=True, blank=True)
    recipients = models.TextField(blank=True, default="")  # who it went to, as a snapshot
    sent_at = models.DateTimeField(null=True, blank=True)
    resend_count = models.IntegerField(default=0)
    skipped_by = models.CharField(max_length=60, blank=True, default="")
    skipped_at = models.DateTimeField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True, default="")
    error_mailed_at = models.DateTimeField(null=True, blank=True)  # when the error mail for this item (it failed for good) was sent
    cr_dt = models.DateTimeField()
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "sched_item"
        constraints = [models.UniqueConstraint(fields=["job_key", "subject_key", "send_date"], name="uniq_sched_item_job_subject_day")]
        indexes = [
            # tab counts (send_date + status) and the Earlier list (newest day first) stay on the index instead of reading the error text and recipient snapshot
            models.Index(fields=["send_date", "status"], name="sched_day_status"),
            models.Index(fields=["-send_date", "-due_at", "-item_id"], name="sched_day_due"),
            # one report's latest runs, and the per-automation counts on Scheduled Mails
            models.Index(fields=["job_key", "-send_date", "-item_id"], name="sched_job_day"),
            models.Index(fields=["job_key", "status", "send_date"], name="sched_job_stat_day"),
            # overdue planned mails (the health check and the sidebar dot)
            models.Index(fields=["status", "due_at"], name="sched_status_due"),
        ]

    def __str__(self):
        return f"{self.job_key}: {self.label} on {self.send_date}"


class SchedHealthEvent(models.Model):
    """One problem the watchdog (manage.py check_scheduler_health) found with the scheduler: the service stopped, mails overdue, the mail server unreachable.
    A row is opened when the problem starts and closed when it is gone. It is how the page shows the last outages, and how the watchdog knows it has
    already told IT, so one problem is one e-mail (see core/scheduler_health.py)."""

    event_id = models.AutoField(primary_key=True)
    kind = models.CharField(max_length=30, db_index=True)  # service_down, overdue, smtp_down
    level = models.CharField(max_length=10)  # warning or critical
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    detail = models.CharField(max_length=500, blank=True, default="")
    alerted_at = models.DateTimeField(null=True, blank=True)  # when IT was e-mailed about it (blank: not, for example alerts were switched off)
    reminder_at = models.DateTimeField(null=True, blank=True)
    recovery_alerted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "sched_health_event"
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.kind} from {self.started_at}"


class SchedHeartbeat(models.Model):
    """One row, id 1: when the scheduler last ran, how it went, and the lock that stops two copies running at once."""

    heartbeat_id = models.IntegerField(primary_key=True)
    last_tick_at = models.DateTimeField(null=True, blank=True)  # the latest run of any kind
    last_service_tick_at = models.DateTimeField(null=True, blank=True)  # the latest run by the scheduler service (run_scheduler): this is what says the service is alive
    last_manual_tick_at = models.DateTimeField(null=True, blank=True)  # the latest "Run it now" on the Scheduled Mails page
    last_tick_ok = models.BooleanField(default=True)
    last_message = models.CharField(max_length=300, blank=True, default="")
    locked_by = models.CharField(max_length=80, blank=True, default="")
    locked_until = models.DateTimeField(null=True, blank=True)
    # "Still alive" of the scheduler service, written every minute while it runs (core/scheduler_health.py), so a crash is seen within minutes, not at the next hour
    last_alive_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)  # when this run of the service started
    stopped_at = models.DateTimeField(null=True, blank=True)  # set when the service was stopped properly (a planned stop); cleared when it starts
    service_host = models.CharField(max_length=80, blank=True, default="")
    service_pid = models.IntegerField(null=True, blank=True)
    # The mail-server check made by the watchdog: whether the default SMTP account could be reached, and how many checks in a row failed
    smtp_ok = models.BooleanField(null=True, blank=True)
    smtp_checked_at = models.DateTimeField(null=True, blank=True)
    smtp_error = models.CharField(max_length=300, blank=True, default="")
    smtp_fail_streak = models.IntegerField(default=0)

    class Meta:
        db_table = "sched_heartbeat"


class DieselPrice(models.Model):
    """The diesel price per litre in force over a period (Rig Performance cost). A supply deal gives a price for a stretch of dates (for example
    a price secured for six months from a start date); the price for a day is the row whose period covers it (the latest start when two do).
    valid_to empty = until a newer row starts. Kept as rows, never overwritten, so an old month always costs at the price of that time."""

    price_id = models.AutoField(primary_key=True)
    price_per_litre = models.DecimalField(max_digits=10, decimal_places=2)
    valid_from = models.DateField()
    valid_to = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=200, blank=True, default="")
    cr_user_id = models.IntegerField(default=0)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "diesel_price"
        ordering = ["-valid_from", "-price_id"]


class RigMonthPlan(models.Model):
    """What Arjun decides for one rig in one month of the Rig Performance report: how many days are ILM days and how many are normal (non-ILM) days,
    and how the normal day's revenue is weighed from the rates (by default 85 % of the R1 rate and 15 % of the R2 rate; it can be changed per rig and
    month). non_ilm_days empty = automatic: the days the rig is on its project in the month (so a rig that starts on the 15th, or ends on the 10th, counts
    only those days) less the ILM days. A rig with no row here has no ILM days, the default weights and automatic days. The projection of the month is
    calculated from this and the project's rates (core/rig_performance_month.py); nothing in it is typed as a projection."""

    plan_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey("MstRig", on_delete=models.CASCADE, db_column="rig_id", related_name="month_plans")
    month = models.DateField()  # the 1st of the month
    # The month's planned rig moves are the child rows of RigPlannedMove (hours, not days).
    non_ilm_days = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    # The weights of the normal day are OPTIONAL: left empty they carry over from the rig's latest earlier month that set them on the same project, else the
    # default 85 / 15 / 0 (core/rig_performance_month.py weights_for). They are typed only for a month that differs; the three go together and add up to 100.
    r1_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    r2_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    r3_pct = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    note = models.CharField(max_length=200, blank=True, default="")
    # A month is closed after its last day (automatically by the first report of the next month, or by hand): its ILM day count is then final, so a later
    # look at the month shows the projection it had. Changing a closed month needs Reopen with a reason (audit history). closed_on empty = open.
    closed_on = models.DateField(null=True, blank=True)
    closed_by = models.IntegerField(null=True, blank=True)  # user id; empty when the system closed it
    closed_note = models.CharField(max_length=200, blank=True, default="")
    cr_user_id = models.IntegerField(default=0)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rig_month_plan"
        unique_together = [("rig", "month")]


class RigPlannedMove(models.Model):
    """One rig move (ILM or IPM) planned for a rig in a month, entered in HOURS: Arjun can add several in a month. The projection prices each on its own: an ILM
    by the rig's ILM Rate Terms over its km (flat up to X km, then a price per km), an IPM at the project's rate of that type; its planned hours come out of
    the month's normal hours. planned_km empty = the km recorded for the move in the drilling records (the first ILM started in the month for the first planned
    ILM, and so on), else 0. What is earned is NOT taken from here: the actual revenue follows the hours logged in the daily reports."""

    move_id = models.AutoField(primary_key=True)
    plan = models.ForeignKey(RigMonthPlan, on_delete=models.CASCADE, db_column="plan_id", related_name="planned_moves")
    move_rate_id = models.IntegerField()  # the Drilling Rate: 6 ILM, 7 IPM - Lateral, 8 IPM - Adjacent
    planned_hours = models.DecimalField(max_digits=7, decimal_places=2)
    planned_km = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    note = models.CharField(max_length=200, blank=True, default="")

    class Meta:
        db_table = "rig_planned_move"
        ordering = ["move_id"]


class IlmRateTerm(models.Model):
    """How an ILM (rig move) is paid on a rig's project: a flat amount for the first upto_km kilometres, then extra_per_km for every kilometre beyond.
    The flat amount is typed here when the contract's own ILM rate (Project Drilling Rates) does not hold it; left empty, the project's ILM rate is used.
    The kilometres of a month come from the drilling records (the distance covered of the wells started that month), the ILM amount of the month is
    flat + (km - upto_km) x extra_per_km when km is over upto_km, and the MIS per day is that amount divided by the ILM days. Separate from the rig's
    other rates so that every project and rig can have its own terms."""

    term_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey("MstRig", on_delete=models.CASCADE, db_column="rig_id", related_name="ilm_terms")
    contract = models.ForeignKey("ProjectContract", on_delete=models.CASCADE, db_column="prj_contract_id", related_name="ilm_terms")
    upto_km = models.DecimalField(max_digits=8, decimal_places=2)
    flat_amount = models.DecimalField(max_digits=14, decimal_places=2, null=True, blank=True)
    extra_per_km = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    note = models.CharField(max_length=200, blank=True, default="")
    cr_user_id = models.IntegerField(default=0)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "ilm_rate_term"
        unique_together = [("rig", "contract")]


class RigToEmailMapping(models.Model):
    """Who gets an alert's mail for ONE rig (legacy eos.Rig_To_Email_Mapping): a user as To, Cc or Bcc of an alert, for a rig, from a date until a date (blank = still).
    The alert's own recipients (Alert To Users) are added to these by the mails that work per rig (the legacy Prc_Rig_To_Email_Mapping_Email_Config), for example
    Drilling Info: Daily Not Entered (alert 231). Company is used by the alerts that filter by company (legacy alert 244)."""

    rig_to_email_mapping_id = models.AutoField(primary_key=True)
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, null=True, blank=True, related_name="alert_recipients")
    user = models.ForeignKey("MstUser", db_column="user_id", on_delete=models.PROTECT, related_name="rig_alert_recipients")
    alert = models.ForeignKey("MailAlertDtl", db_column="alert_id", on_delete=models.PROTECT, null=True, blank=True, related_name="rig_recipients")
    company = models.ForeignKey(MstCompany, db_column="company_id", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    addressee_type = models.CharField(max_length=1, null=True, blank=True)  # T, C or B
    from_dt = models.DateField()
    to_dt = models.DateField(null=True, blank=True)
    cr_user_id = models.IntegerField(default=0)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rig_to_email_mapping"


class MailRedirectSetting(models.Model):
    """One row, id 1: the mail redirect as an App Admin set it on the Mail Controls page. With no row, the .env values (MAIL_REDIRECT, MAIL_REDIRECT_TO) apply."""

    mail_redirect_id = models.IntegerField(primary_key=True)
    enabled = models.BooleanField(default=False)
    redirect_to = models.TextField(blank=True, default="")  # comma separated addresses
    changed_by = models.CharField(max_length=100, blank=True, default="")
    changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mail_redirect_setting"


class MailSummarySetting(models.Model):
    """One row, id 1: the Daily Mail Summary and the error-mail recipients as an App Admin set them on the Mail Controls page.
    The summary's own settings count only once they have been saved on the page (`summary_saved`); until then the .env values (MAIL_SUMMARY, MAIL_SUMMARY_TO,
    MAIL_SUMMARY_TIME) apply. `error_to` is the list of people told when an automatic mail has finally failed: NULL = no choice made on the page, so the .env
    SCHEDULER_ERROR_MAIL_TO applies; an empty text = nobody (a choice made on the page)."""

    mail_summary_id = models.IntegerField(primary_key=True)
    summary_saved = models.BooleanField(default=False)
    summary_on = models.BooleanField(default=False)
    send_time = models.CharField(max_length=5, default="22:00")  # HH:MM, 24-hour
    summary_to = models.TextField(blank=True, default="")  # comma separated addresses
    same_as_error = models.BooleanField(default=True)  # send it to the error-mail recipients instead of the list above
    send_when_quiet = models.BooleanField(default=True)  # send it even when no mail went out
    grouped = models.BooleanField(default=True)  # one row per mail type (True) or one row per mail (False)
    error_to = models.TextField(null=True, blank=True)
    changed_by = models.CharField(max_length=100, blank=True, default="")
    changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mail_summary_setting"


class SeroOutfit(models.Model):
    """One look for the Sero mascot (Admin > Home Page > Customise Sero): a name and a `look`, a small JSON document made of the dress-up kit's parts and colours
    (head, top with a print and trim, neck, face, extra). It is validated by core/sero_look.py and drawn by the frontend; it is never markup. `in_pool` puts the outfit
    in the single pool the daily pick draws from."""

    outfit_id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=60)
    look = PortableJSONField(default=dict)
    in_pool = models.BooleanField(default=False)
    posted_by_name = models.CharField(max_length=60, null=True, blank=True)
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "sero_outfit"

    def __str__(self):
        return self.name


class SeroSetting(models.Model):
    """One row, id 1: what Sero wears on days with no banner that names an outfit. Weekdays and weekends each have a mode: plain (his usual look), fixed (one chosen outfit)
    or daily (one outfit a day from the pool, the same for everyone). `starters_made` is set once the ready-made outfits have been added, so ones an admin deletes do not come back."""

    sero_setting_id = models.IntegerField(primary_key=True)
    weekday_mode = models.CharField(max_length=5, default="plain")
    weekday_outfit = models.IntegerField(null=True, blank=True)
    weekend_mode = models.CharField(max_length=5, default="plain")
    weekend_outfit = models.IntegerField(null=True, blank=True)
    starters_made = models.BooleanField(default=False)
    changed_by = models.CharField(max_length=100, blank=True, default="")
    changed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "sero_setting"


class MstCrewGrp(models.Model):
    """Crew group of a rig: the name (A, B ...) and the hitch length (legacy Mst_Crew_Grp, 130 rows). An employee belongs to one group at a time (hr.CrewGrpDtl)."""

    crew_grp_id = models.AutoField(primary_key=True)
    crew_grp_name = models.CharField(max_length=3)
    rig = models.ForeignKey(MstRig, db_column="rig_id", on_delete=models.PROTECT, related_name="crew_groups")
    hitch = models.PositiveSmallIntegerField()
    cr_user_id = models.IntegerField()
    cr_dt = models.DateTimeField()
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_crew_grp"
        constraints = [models.UniqueConstraint(fields=["rig", "crew_grp_name"], name="uq_mst_crew_grp_rig_name")]

    def __str__(self):
        return f"{self.crew_grp_name} ({self.rig})"


class MstRelation(models.Model):
    """Relation of a family member or next of kin: Father, Spouse ... (legacy Mst_Relation_Dtl, 11 rows)."""

    relation_id = models.AutoField(primary_key=True)
    relation = models.CharField(max_length=30)
    cr_user_id = models.IntegerField(null=True, blank=True)
    cr_dt = models.DateTimeField(null=True, blank=True)
    mod_user_id = models.IntegerField(null=True, blank=True)
    mod_dt = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "mst_relation"

    def __str__(self):
        return self.relation


class Downtime(models.Model):
    """A planned (or sudden) period when the system is closed to everyone except App Admins. Managed on Admin > Planned Downtime (core/downtime.py).
    status: draft -> planned -> active -> ended; cancelled from draft, planned or active. At most one downtime is active at a time."""

    downtime_id = models.AutoField(primary_key=True)
    title = models.CharField(max_length=120)
    reason = models.TextField(blank=True, default="")  # for the admins
    message = models.TextField(blank=True, default="")  # what people are told
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()  # the expected end; moves when extended
    status = models.CharField(max_length=10, default="draft", db_index=True)
    auto_start = models.BooleanField(default=True)
    auto_end = models.BooleanField(default=False)
    notice_hours = models.CharField(max_length=40, blank=True, default="24,1")  # advance notices: hours before the start, comma separated
    notices_sent = models.CharField(max_length=60, blank=True, default="")  # the notice hours already dealt with
    audience_all = models.BooleanField(default=True)  # every active user with an e-mail address
    audience_emails = models.TextField(blank=True, default="")  # when not all: addresses, comma separated
    pause_mail = models.BooleanField(default=True)  # the scheduler sends no automatic mail while it is active (it goes after)
    actual_start = models.DateTimeField(null=True, blank=True)
    actual_end = models.DateTimeField(null=True, blank=True)
    created_by = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    log = models.TextField(blank=True, default="[]")  # JSON list of {at, by, what}

    class Meta:
        db_table = "downtime"
