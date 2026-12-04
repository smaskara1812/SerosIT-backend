"""Checks the employee resume (Rig Personnel > FS Employee > Resume): upload / replace / remove through the endpoint with its rights and file guard, files kept on replace, the
signed link, the "Resume missing" filter, a zip opened into a previewable file (one file only, wrong extension corrected, bad content refused), Make employee copying the
applicant's CV, and the old Resume Path text no longer editable.

    cd backend
    .venv/bin/python scripts/check_employee_resume.py

Runs inside one transaction that is rolled back; files written to media/fs_emp_resume are removed. Exits with status 1 if any check fails.
"""

import datetime
import io
import os
import sys
import tempfile
import types
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django

django.setup()

from django.db import transaction

FAILED = []
CREATED = []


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

    from core.media_uploads import store_resume
    from core.models import MstFsEmployee, MstUser, MstUserFsCatgMapping, UserPermission, UserProfile
    from core.permissions import invalidate_user_access
    from hr import employee_transfer as et

    emp = MstFsEmployee.objects.filter(fs_emp_active="Y").order_by("-pk").first()
    MstFsEmployee.objects.filter(pk=emp.pk).update(dms_path_resume=None)
    root = str(settings.MEDIA_ROOT)

    def client(login, flags):
        mst = MstUser.objects.create(user_name=login, user_login_id=login, user_active="Y", user_type_id="N", user_from=datetime.date(2020, 1, 1), cr_user_id=1,
                                     cr_dt=timezone.now(), user_email=f"{login}@example.com")
        UserProfile.objects.create(user_id=mst.user_id, user_login_id=login, is_app_admin=False)
        UserPermission.objects.create(user_id=mst.user_id, menu_key="hr.fs_employee", can_view="view" in flags, can_add=False, can_edit="edit" in flags, can_delete=False, can_export=False)
        MstUserFsCatgMapping.objects.create(user_id=mst.user_id, fs_category_id=emp.fs_category_id, mapping_from=datetime.date(2020, 1, 1), cr_user_id=1, cr_dt=timezone.now())
        invalidate_user_access(login)
        c = APIClient(HTTP_HOST="localhost")
        c.force_authenticate(get_user_model().objects.create_user(username=login, password="x"))
        return c

    base = f"/api/hr/fs-employee-records/{emp.pk}/"
    viewer, editor = client("res_view", ("view",)), client("res_edit", ("view", "edit"))
    import re
    from core.media_uploads import resume_stem

    stem_prefix = re.sub(r"[^A-Za-z0-9]+", "_", str(emp).encode("ascii", "ignore").decode()).strip("_") + f"_resume_{datetime.date.today():%m%y}"
    expected_first = resume_stem(str(emp), "fs_emp_resume")  # this employee may already have a file from the migration, then the number is added
    pdf = lambda: SimpleUploadedFile("cv.pdf", b"%PDF-1.4 test", content_type="application/pdf")

    check("view right cannot upload", viewer.post(f"{base}resume/", {"file": pdf()}, format="multipart").status_code == 403)
    r = editor.post(f"{base}resume/", {"file": pdf()}, format="multipart")
    path = r.json().get("dms_path_resume") if r.status_code == 200 else None
    CREATED.append(path)
    check("edit right uploads a resume", r.status_code == 200 and path and path.startswith("fs_emp_resume/") and path.endswith(".pdf") and os.path.basename(path).startswith(stem_prefix), r.content[:200])
    check("the record answers with a link to it", bool(r.json().get("resume_url")) and "/api/media/fs_emp_resume/" in r.json()["resume_url"])
    check("the file is named <name>_resume_<mmyy> and the record shows the name", r.json().get("resume_name") == os.path.basename(path) and os.path.basename(path) == expected_first + ".pdf" and expected_first.startswith(stem_prefix), r.json().get("resume_name"))
    check("the file is on disk", bool(path) and os.path.isfile(os.path.join(root, path)))
    check("a zip upload is refused", editor.post(f"{base}resume/", {"file": SimpleUploadedFile("a.zip", b"PK\x03\x04xx")}, format="multipart").status_code == 400)
    check("a renamed program is refused", editor.post(f"{base}resume/", {"file": SimpleUploadedFile("a.pdf", b"MZ\x90\x00")}, format="multipart").status_code == 400)
    check("over 10 MB is refused", editor.post(f"{base}resume/", {"file": SimpleUploadedFile("a.pdf", b"%PDF-" + b"0" * (10 * 1024 * 1024 + 10))}, format="multipart").status_code == 400)
    check("the old Resume Path text can't be typed in", editor.patch(base, {"dms_path_resume": "http://x/y"}, format="json").status_code == 200 and MstFsEmployee.objects.get(pk=emp.pk).dms_path_resume == path)

    r2 = editor.post(f"{base}resume/", {"file": pdf()}, format="multipart")
    path2 = r2.json().get("dms_path_resume")
    CREATED.append(path2)
    check("a second upload in the same month gets a number, the old one is kept", bool(path2) and path2 != path and os.path.basename(path2).startswith(stem_prefix) and os.path.basename(path2) != os.path.basename(path) and os.path.isfile(os.path.join(root, path)) and os.path.isfile(os.path.join(root, path2)))
    check("the list can show who has no resume", emp.pk not in {x["fs_emp_id"] for x in editor.get(f"/api/hr/fs-employee-records/?resume=missing&search={emp.fs_emp_lname}&page_size=500").json()["results"]})
    check("the Present filter lists them", emp.pk in {x["fs_emp_id"] for x in editor.get(f"/api/hr/fs-employee-records/?resume=present&search={emp.fs_emp_lname}&page_size=500").json()["results"]})
    check("remove clears it, the file stays", editor.delete(f"{base}resume/").status_code == 200 and MstFsEmployee.objects.get(pk=emp.pk).dms_path_resume is None and os.path.isfile(os.path.join(root, path2)))
    check("…and no longer in the Present list", emp.pk not in {x["fs_emp_id"] for x in editor.get(f"/api/hr/fs-employee-records/?resume=present&search={emp.fs_emp_lname}&page_size=500").json()["results"]})
    check("…and the employee is back in the missing list", emp.pk in {x["fs_emp_id"] for x in editor.get(f"/api/hr/fs-employee-records/?resume=missing&search={emp.fs_emp_lname}&page_size=500").json()["results"]})

    # a zip becomes a previewable file
    tmp = tempfile.mkdtemp()

    def make_zip(name, members):
        p = os.path.join(tmp, name)
        with zipfile.ZipFile(p, "w") as z:
            for n, data in members:
                z.writestr(n, data)
        return p

    new, err = store_resume(make_zip("one.zip", [("resume.pdf", b"%PDF-1.4 hello")]), str(emp))
    CREATED.append(new)
    check("a zip with one file is opened and stored as that file", new and new.endswith(".pdf") and not err and open(os.path.join(root, new), "rb").read() == b"%PDF-1.4 hello", (new, err))
    new, err = store_resume(make_zip("rtf.zip", [("x.doc", b"{\\rtf1 hello")]), str(emp))
    CREATED.append(new)
    check("an RTF saved as .doc is kept as .rtf", bool(new) and new.endswith(".rtf"), (new, err))
    new, err = store_resume(make_zip("jpg.zip", [("x.png", b"\xff\xd8\xff\xe0JFIF")]), str(emp))
    CREATED.append(new)
    check("a JPEG saved as .png is kept as .jpg", bool(new) and new.endswith(".jpg"), (new, err))
    check("a zip with two files is refused", store_resume(make_zip("two.zip", [("a.pdf", b"%PDF-1"), ("b.pdf", b"%PDF-1")]), emp.pk)[1] is not None)
    check("a zip holding a program is refused", store_resume(make_zip("exe.zip", [("a.exe", b"MZ")]), str(emp))[1] is not None)
    slip = store_resume(make_zip("slip.zip", [("../../evil.pdf", b"%PDF-1")]), str(emp))
    CREATED.append(slip[0])
    check("a zip with a path in the name stays inside the folder", slip[0] is None or (os.path.dirname(slip[0]) == "fs_emp_resume" and not os.path.exists(os.path.join(root, "..", "evil.pdf"))))
    bad = os.path.join(tmp, "bad.zip")
    open(bad, "wb").write(b"not a zip")
    check("a damaged zip is refused", store_resume(bad, str(emp))[1] is not None)

    # an applicant's CV is a file that opens, never a zip
    from hr.views import applicants as appl_views

    check("an applicant's CV can't be a zip", ".zip" not in appl_views.CV_EXTENSIONS and ".pdf" in appl_views.CV_EXTENSIONS and ".rtf" in appl_views.CV_EXTENSIONS)
    check("a file name has no odd characters", resume_stem("Zoë O'Brien-Smith / x", "fs_emp_resume").startswith("Zoe_O_Brien_Smith_x_resume_"))

    # Make employee copies the applicant's CV
    rel = "fs_applicant_cv/_check_resume.zip"
    os.makedirs(os.path.join(root, "fs_applicant_cv"), exist_ok=True)
    cvzip = make_zip("cv.zip", [("my cv.pdf", b"%PDF-1.4 applicant")])
    import shutil

    shutil.copy2(cvzip, os.path.join(root, rel))
    try:
        got = et._copy_resume(types.SimpleNamespace(cv_path=rel, prv_fs_emp_id=None), emp)
        CREATED.append(got)
        check("Make employee files the applicant's CV as the employee's own resume", bool(got) and got.startswith("fs_emp_resume/") and got.endswith(".pdf") and open(os.path.join(root, got), "rb").read().endswith(b"applicant"), got)
        check("no CV means no resume", et._copy_resume(types.SimpleNamespace(cv_path=None, prv_fs_emp_id=None), emp) is None)
        check("an old placeholder is not copied", et._copy_resume(types.SimpleNamespace(cv_path="N/Images/Emp_Documents/1.zip", prv_fs_emp_id=None), emp) is None)
        former = MstFsEmployee.objects.exclude(pk=emp.pk).first()
        MstFsEmployee.objects.filter(pk=former.pk).update(dms_path_resume=path2)
        got2 = et._copy_resume(types.SimpleNamespace(cv_path=None, prv_fs_emp_id=former.pk), emp)
        CREATED.append(got2)
        check("a re-hire without a CV takes the former employee's resume", bool(got2) and got2.endswith(".pdf") and got2 != path2, got2)
    finally:
        os.remove(os.path.join(root, rel))


if __name__ == "__main__":
    try:
        with transaction.atomic():
            run()
            transaction.set_rollback(True)
    finally:
        from django.conf import settings

        for p in CREATED:
            if p and os.path.isfile(os.path.join(str(settings.MEDIA_ROOT), p)):
                os.remove(os.path.join(str(settings.MEDIA_ROOT), p))
    if FAILED:
        print(f"\n{len(FAILED)} FAILED: " + "; ".join(FAILED))
        sys.exit(1)
    print("\nAll checks passed.")
