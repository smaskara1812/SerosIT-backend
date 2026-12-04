"""Checks Rig Personnel > FS Certificates (/api/hr/fs-certificates/): rights, FS-category limit, the date / number / Well Control (level, institute) rules,
uniqueness, locked fields, renewal (valid-till moves later and the file goes out of date), inactive rules, file upload and its guard, filters and export.

    cd backend
    .venv/bin/python scripts/check_fs_certificates.py

Runs inside one transaction that is rolled back (a test file written to media/fs_certificates is removed). Exits with status 1 if any check fails.
"""

import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.db import transaction

FAILED = []


def check(label, ok, detail=""):
    print(f"  {'ok  ' if ok else 'FAIL'}  {label}" + (f"   [{detail}]" if detail and not ok else ""))
    if not ok:
        FAILED.append(label)


def run():
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.utils import timezone
    from rest_framework.test import APIClient

    from core.models import MstCert, MstCertInstitute, MstFsCategory, MstFsEmployee, MstUser, MstUserFsCatgMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access
    from hr.models import FsCertificates

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y").order_by("-pk").first()
    plain = MstCert.objects.exclude(pk=60).first()
    wc = MstCert.objects.get(pk=60)
    inst = MstCertInstitute.objects.first()
    other_loc_inst = MstCertInstitute.objects.exclude(location_id=inst.location_id).first()
    today = datetime.date.today()
    d = lambda days: (today + datetime.timedelta(days=days)).isoformat()

    def client(login, flags, category=None):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        if flags:
            UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.fs_certificates", can_view="view" in flags, can_add="add" in flags, can_edit="edit" in flags,
                                          can_delete="delete" in flags, can_export="export" in flags)
        MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=category or emp.fs_category_id, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                            cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    base = "/api/hr/fs-certificates/"
    none, viewer = client("cert_none", ()), client("cert_view", ("view",))
    full = client("cert_full", ("view", "add", "edit", "delete", "export"))
    body = {"fs_emp": emp.pk, "cert": plain.pk, "fs_cert_no": "ab-12/3", "fs_cert_dt": d(-400), "fs_cert_valid_till": d(300)}

    check("no right: refused", none.get(base).status_code == 403)
    check("view right lists", viewer.get(base).status_code == 200)
    check("view right cannot add", viewer.post(base, body, format="json").status_code == 403)
    r = full.post(base, body, format="json")
    check("a certificate can be added", r.status_code == 201, r.content[:250])
    new = r.json() if r.status_code == 201 else {}
    pk = new.get("fs_certificate_id")
    check("number in capitals, active by default, no file yet", new.get("fs_cert_no") == "AB-12/3" and new.get("fs_cert_active") == "Y" and new.get("file_state") == "none"
          and new.get("cert_level") is None, str(new)[:250])

    def bad(label, extra, field, text=None, drop=()):
        b = {k: v for k, v in {**body, **extra}.items() if k not in drop}
        b["fs_cert_no"] = b.get("fs_cert_no", "") if "fs_cert_no" in extra else "Z" + str(abs(hash(label)) % 10 ** 6)
        r = full.post(base, b, format="json")
        check(label, r.status_code == 400 and field in r.json() and (text is None or text in str(r.json()[field])), r.content[:250])

    bad("certificate date is required", {"fs_cert_dt": None}, "fs_cert_dt")
    bad("certificate date not in the future", {"fs_cert_dt": d(5)}, "fs_cert_dt")
    bad("valid-till is required", {"fs_cert_valid_till": None}, "fs_cert_valid_till")
    bad("valid-till must be after the certificate date", {"fs_cert_valid_till": d(-401)}, "fs_cert_valid_till")
    bad("number: letters, digits, / and - only", {"fs_cert_no": "AB 12*"}, "fs_cert_no")
    bad("same employee + certificate + number is refused", {"fs_cert_no": "ab-12/3"}, "fs_cert_no", "already has")
    bad("Well Control needs a level", {"cert": 60}, "cert_level")
    bad("level must be one of the two", {"cert": 60, "cert_level": "Other"}, "cert_level")
    wcb = {"cert": 60, "cert_level": "IWCF - Driller Certificate", "location": inst.location_id}
    r = full.post(base, {**body, **wcb, "fs_cert_no": "WC1"}, format="json")
    multi = MstCertInstitute.objects.filter(location_id=inst.location_id).count() > 1
    if multi:
        check("several institutes in the location: one must be chosen", r.status_code == 400 and "institute" in r.json(), r.content[:200])
        r = full.post(base, {**body, **wcb, "fs_cert_no": "WC1", "institute": inst.pk}, format="json")
    check("Well Control with level and institute is saved (institute name kept as text)", r.status_code == 201 and r.json()["cert_institute"] == inst.cert_institute_name
          and r.json()["institute_name"] == inst.cert_institute_name, r.content[:250])
    if other_loc_inst:
        bad("institute must belong to the chosen location", {**wcb, "institute": other_loc_inst.pk}, "institute", "not in the chosen")
    r = full.post(base, {**body, "fs_cert_no": "NOLEV", "cert_level": "IWCF - Driller Certificate", "institute": inst.pk}, format="json")
    check("a level or institute on another certificate is dropped", r.status_code == 201 and r.json()["cert_level"] is None and r.json()["institute"] is None, r.content[:200])

    # locked fields and renewal
    other_emp = MstFsEmployee.objects.exclude(pk=emp.pk).first()
    check("the employee cannot be changed", full.patch(f"{base}{pk}/", {"fs_emp": other_emp.pk}, format="json").status_code == 400)
    check("the number cannot be changed", full.patch(f"{base}{pk}/", {"fs_cert_no": "NEW1"}, format="json").status_code == 400)
    check("the date cannot be changed", full.patch(f"{base}{pk}/", {"fs_cert_dt": d(-399)}, format="json").status_code == 400)
    r = full.patch(f"{base}{pk}/", {**body, "fs_cert_no": "ab-12/3", "fs_cert_valid_till": d(299)}, format="json")
    check("valid-till cannot move earlier", r.status_code == 400 and "previous one" in str(r.content), r.content[:200])

    # file
    pdf = SimpleUploadedFile("c.pdf", b"%PDF-1.4\n%test\n", content_type="application/pdf")
    r = viewer.post(f"{base}{pk}/file/", {"file": pdf}, format="multipart")
    check("view right cannot upload", r.status_code == 403)
    pdf = SimpleUploadedFile("c.pdf", b"%PDF-1.4\n%test\n", content_type="application/pdf")
    r = full.post(f"{base}{pk}/file/", {"file": pdf}, format="multipart")
    path = r.json().get("fs_cert_path", "") if r.status_code == 200 else ""
    check("a pdf is stored", r.status_code == 200 and path.startswith("fs_certificates/") and r.json()["file_state"] == "current" and r.json()["file_url"], r.content[:250])
    bad_file = SimpleUploadedFile("c.exe", b"MZ", content_type="application/octet-stream")
    check("other file types are refused", full.post(f"{base}{pk}/file/", {"file": bad_file}, format="multipart").status_code == 400)
    big = SimpleUploadedFile("big.pdf", b"%PDF" + b"0" * (6 * 1024 * 1024), content_type="application/pdf")
    check("a file over 5 MB is refused", full.post(f"{base}{pk}/file/", {"file": big}, format="multipart").status_code == 400)
    r = full.patch(f"{base}{pk}/", {**body, "fs_cert_no": "ab-12/3", "fs_cert_valid_till": d(400)}, format="json")
    check("a renewal is saved and the file is marked out of date", r.status_code == 200 and r.json()["file_state"] == "stale", r.content[:250])
    pdf = SimpleUploadedFile("c2.pdf", b"%PDF-1.4\n%test2\n", content_type="application/pdf")
    r = full.post(f"{base}{pk}/file/", {"file": pdf}, format="multipart")
    check("a new file makes it current again (old file kept)", r.status_code == 200 and r.json()["file_state"] == "current" and r.json()["fs_cert_path"] != path)
    for p in (path, r.json().get("fs_cert_path")):
        if p:
            try:
                os.remove(os.path.join(settings.MEDIA_ROOT, p))
            except OSError:
                pass

    # inactive rules
    r = full.patch(f"{base}{pk}/", {**body, "fs_cert_no": "ab-12/3", "fs_cert_valid_till": d(400), "fs_cert_active": "N"}, format="json")
    check("cannot deactivate a certificate that has not expired", r.status_code == 400 and "fs_cert_active" in r.json(), r.content[:200])
    old = FsCertificates.objects.create(fs_emp=emp, cert=plain, fs_cert_no="OLD1", fs_cert_dt=today - datetime.timedelta(days=900), fs_cert_valid_till=today - datetime.timedelta(days=30),
                                        fs_cert_path="", fs_cert_active="Y", cr_user_id=1, cr_dt=timezone.now())
    r = full.patch(f"{base}{old.pk}/", {"fs_cert_active": "N"}, format="json")
    check("an expired certificate can be made inactive", r.status_code == 200 and r.json()["fs_cert_active"] == "N", r.content[:200])
    pdf = SimpleUploadedFile("c.pdf", b"%PDF-1.4\n", content_type="application/pdf")
    check("the file of an inactive certificate is frozen", full.post(f"{base}{old.pk}/file/", {"file": pdf}, format="multipart").status_code == 400)
    check("valid-till of an inactive certificate is frozen", full.patch(f"{base}{old.pk}/", {"fs_cert_valid_till": d(10)}, format="json").status_code == 400)

    # lists, filters, export
    check("filter: expired", all(x["fs_cert_valid_till"] < today.isoformat() for x in full.get(f"{base}?validity=expired&page_size=50").json()["results"]))
    r = full.get(f"{base}?validity=soon&page_size=50").json()["results"]
    check("filter: expiring in 90 days", all(today.isoformat() <= x["fs_cert_valid_till"] <= d(90) for x in r))
    check("filter: file missing", all(x["file_state"] != "current" for x in full.get(f"{base}?file=missing&page_size=50").json()["results"]))
    check("filter: by employee and active", all(x["fs_emp"] == emp.pk and x["fs_cert_active"] == "Y" for x in full.get(f"{base}?fs_emp={emp.pk}&active=Y").json()["results"]))
    check("export works", full.get(f"{base}export/").status_code == 200)
    check("viewer without export is refused", viewer.get(f"{base}export/").status_code == 403)
    elsewhere = MstFsCategory.objects.exclude(pk=emp.fs_category_id).first()
    if elsewhere:
        out = client("cert_out", ("view", "add"), category=elsewhere.pk)
        check("another FS category's rows are not visible", out.get(f"{base}{pk}/").status_code == 404)
        check("cannot add for another category's employee", out.post(base, {**body, "fs_cert_no": "OUT1"}, format="json").status_code == 400)
    check("delete refused without the right", viewer.delete(f"{base}{pk}/").status_code == 403)
    check("delete works with the right", full.delete(f"{base}{pk}/").status_code == 204)

    # old rows hold a blank Active flag: it reads and filters as inactive, and can be reactivated
    blank = FsCertificates.objects.create(fs_emp=emp, cert=plain, fs_cert_no="BLANK1", fs_cert_dt=today - datetime.timedelta(days=900), fs_cert_valid_till=today + datetime.timedelta(days=60),
                                          fs_cert_path="", fs_cert_active="", cr_user_id=1, cr_dt=timezone.now())
    check("a blank Active reads as N", full.get(f"{base}{blank.pk}/").json()["fs_cert_active"] == "N")
    check("the Inactive filter includes blank rows", blank.pk in [x["fs_certificate_id"] for x in full.get(f"{base}?active=N&page_size=200&search=BLANK1").json()["results"]])
    check("the Active filter leaves them out", blank.pk not in [x["fs_certificate_id"] for x in full.get(f"{base}?active=Y&page_size=200&search=BLANK1").json()["results"]])
    r = full.patch(f"{base}{blank.pk}/", {"fs_cert_active": "Y", "fs_cert_valid_till": d(200)}, format="json")
    check("a blank row can be reactivated and renewed in one save", r.status_code == 200 and r.json()["fs_cert_active"] == "Y", r.content[:200])

    # legacy trigger: adding a certificate deactivates the same employee's older EXPIRED rows of that certificate (not the new one, not valid ones, not other certificates)
    older = FsCertificates.objects.create(fs_emp=emp, cert=plain, fs_cert_no="T-OLD", fs_cert_dt=today - datetime.timedelta(days=900), fs_cert_valid_till=today - datetime.timedelta(days=100),
                                          fs_cert_path="", fs_cert_active="Y", cr_user_id=1, cr_dt=timezone.now())
    valid = FsCertificates.objects.create(fs_emp=emp, cert=plain, fs_cert_no="T-VALID", fs_cert_dt=today - datetime.timedelta(days=100), fs_cert_valid_till=today + datetime.timedelta(days=100),
                                          fs_cert_path="", fs_cert_active="Y", cr_user_id=1, cr_dt=timezone.now())
    nolv = FsCertificates.objects.create(fs_emp=emp, cert=plain, fs_cert_no="T-NOLV", fs_cert_path="", fs_cert_active="Y", cr_user_id=1, cr_dt=timezone.now())
    elsewhere_cert = MstCert.objects.exclude(pk__in=(plain.pk, 60)).first()
    diff = FsCertificates.objects.create(fs_emp=emp, cert=elsewhere_cert, fs_cert_no="T-DIFF", fs_cert_dt=today - datetime.timedelta(days=900),
                                         fs_cert_valid_till=today - datetime.timedelta(days=100), fs_cert_path="", fs_cert_active="Y", cr_user_id=1, cr_dt=timezone.now())
    r = full.post(base, {**body, "fs_cert_no": "T-NEW"}, format="json")
    ids = {k: FsCertificates.objects.get(pk=v.pk).fs_cert_active for k, v in (("older", older), ("valid", valid), ("nolv", nolv), ("diff", diff))}
    check("a new certificate deactivates the older expired one of the same kind", r.status_code == 201 and ids["older"] == "N", str(ids))
    check("...but not a valid one, one with no valid-until, or another certificate", ids["valid"] == "Y" and ids["nolv"] == "Y" and ids["diff"] == "Y", str(ids))
    check("...and not the new row", FsCertificates.objects.get(pk=r.json()["fs_certificate_id"]).fs_cert_active == "Y")

    # a legacy row with gaps can still be edited
    legacy = FsCertificates.objects.create(fs_emp=emp, cert=wc, fs_cert_no=None, fs_cert_dt=None, fs_cert_valid_till=None, fs_cert_path="N/Images/Fs_Certificates/9.pdf",
                                           fs_cert_active="Y", cr_user_id=1, cr_dt=timezone.now())
    r = full.patch(f"{base}{legacy.pk}/", {"fs_cert_dt": d(-100), "fs_cert_valid_till": d(100), "cert_level": "IWCF - Driller Certificate"}, format="json")
    check("a legacy row with empty date, valid-till and level can be completed", r.status_code == 200, r.content[:250])
    admin = get_user_model().objects.get(username="admin")
    c = APIClient(HTTP_HOST="localhost")
    c.force_authenticate(admin)
    check("the built-in admin can add", c.post(base, {**body, "fs_cert_no": "ADM1"}, format="json").status_code == 201)


with transaction.atomic():
    run()
    transaction.set_rollback(True)

print("\nAll checks passed." if not FAILED else f"\n{len(FAILED)} check(s) FAILED: " + "; ".join(FAILED))
sys.exit(1 if FAILED else 0)
