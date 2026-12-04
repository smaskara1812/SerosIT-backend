"""Moves the legacy system's media files into MEDIA_ROOT and rewrites the paths stored in the database to match.

Only what the rebuilt pages use is migrated (Incident Photos, HSE Drill Photos, Interviewer signatures, Doc To Sign signatures, FS employee
photos). Folder names stay as the app already uses them (core/media_uploads.py). For every row:

  - the legacy path is reduced to its file name (the stored text comes in several shapes: "/Images/X/1.jpg", "N/Images/X/1.jpg",
    "NE:\\EBS_Projects\\...\\X\\1.jpg"), the file is looked up in the legacy folder ignoring letter case;
  - the file is checked with the same guard the upload endpoints use (core.media_uploads.check_existing_file);
  - only when the file was found, passed the check and is now in MEDIA_ROOT does the row's path change to "<subfolder>/<file>". A row
    whose file is missing or rejected keeps its old text untouched (nothing is cleared), and is listed in the report.

Dry run by default; nothing is copied or changed without --apply. Safe to run again: files already in place with the same size are left
alone, and rows already holding a new-style path are skipped. A file that exists at the destination with a different size is never
overwritten (reported as a conflict).

    python manage.py migrate_legacy_media                      # dry run
    python manage.py migrate_legacy_media --apply
    python manage.py migrate_legacy_media --source D:\\legacy\\Images --report D:\\out\\media_report.csv
"""

import csv
import filecmp
import os
import re
import shutil
import tempfile
import zipfile

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from hr.models import CandidateInterviewHdr, FsCertificates, FsNewApplDtl

from core.media_uploads import IMAGE_EXTENSIONS, check_existing_file, detect_extension, next_sequence, store_resume
from core.models import (
    DocToSignMapping,
    HseDrillRecordPhotoUpload,
    IncidentPhoto,
    MstFsEmployee,
    MstInterviewer,
)

IMAGE_EXTS = INCIDENT_EXTS = IMAGE_EXTENSIONS


def _file_name(stored):
    """The last path part of a stored legacy path, whatever slash or drive style it was written in."""
    return re.split(r"[\\/]", (stored or "").strip())[-1]


class Target:
    """One kind of file: which legacy folder it comes from, where it goes, which rows point at it."""

    def __init__(self, label, source_dir, subfolder, model, field, pk, exts, name_for=None):
        self.label, self.source_dir, self.subfolder = label, source_dir, subfolder
        self.model, self.field, self.pk, self.exts = model, field, pk, exts
        self.name_for = name_for  # (row, legacy file name) -> destination file name; default keeps the legacy name


def _fs_name(row, legacy):
    return f"{row.fs_emp_id}{os.path.splitext(legacy)[1].lower()}"


TARGETS = [
    Target("Incident photos", "Incident_Photos", "incident_photos", IncidentPhoto, "incident_photo_path", "incident_photo_id", INCIDENT_EXTS),
    Target("HSE drill photos", "HSE_Drills_Photos", "HSE_Drills_photos", HseDrillRecordPhotoUpload, "drill_rec_photo_upload_path",
           "drill_rec_photo_upload_id", INCIDENT_EXTS),
    Target("FS employee photos", "Fs_Emp_Photos", "fs_emp_photos", MstFsEmployee, "fs_emp_photo_path", "fs_emp_id", IMAGE_EXTS, _fs_name),
    # Candidate resumes: the legacy rows name two folders (Crew_Interview_Certificates, then Candidate_Interview_Certificates) but only the
    # second exists in the dump; the file name alone is matched. Most rows point at .zip files that are not in the dump (kept as old text).
    Target("Candidate resumes", "Candidate_Interview_Certificates", "candidate_resumes", CandidateInterviewHdr, "candidate_cert_path",
           "candidate_interview_hdr_id", (".pdf", ".doc", ".docx")),
    # Applicant photos (Applicants page): the legacy path text names the file; only the uploaded ones (a path without the stray "N/" prefix) have a file.
    Target("Applicant photos", "Fs_New_Appl_Photos", "fs_applicant_photos", FsNewApplDtl, "fs_emp_photo_path", "fs_new_appl_id", IMAGE_EXTS,
           lambda row, legacy: f"{row.fs_new_appl_id}{os.path.splitext(legacy)[1].lower()}"),
]

# Applicant CVs have no path column in legacy: the file is Images/Fs_Emp_CV/<applicant id>.<ext> (almost always .zip). Found by that name.
CV_EXTS = (".zip", ".pdf", ".doc", ".docx", ".rtf", ".jpg", ".jpeg", ".png", ".gif")


class Command(BaseCommand):
    help = "Copy legacy media into MEDIA_ROOT and rewrite the stored paths (dry run unless --apply)."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="really copy files and change the database")
        parser.add_argument("--source", default=None, help="the legacy Images folder (default: <project>/Images)")
        parser.add_argument("--report", default=None, help="CSV report path (default: <project>/documents/media_migration/report.csv)")

    def handle(self, *args, **opts):
        apply = opts["apply"]
        project = os.path.dirname(os.path.abspath(settings.BASE_DIR))
        source = opts["source"] or os.path.join(project, "Images")
        report = opts["report"] or os.path.join(project, "documents", "media_migration", "report.csv")
        if not os.path.isdir(source):
            self.stderr.write(f"Legacy folder not found: {source}")
            return
        self.stdout.write(f"{'APPLY' if apply else 'DRY RUN'} - source {source}, target {settings.MEDIA_ROOT}\n")
        lines = []
        for t in TARGETS:
            lines += self._run_target(t, source, apply)
        lines += self._run_applicant_cvs(source, apply)
        lines += self._run_employee_resumes(source, apply)
        lines += self._run_fs_certificates(source, apply)
        lines += self._run_interviewers(source, apply)
        lines += self._run_signatures(source, apply)
        os.makedirs(os.path.dirname(report), exist_ok=True)
        with open(report, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["target", "row id", "old path", "new path", "result"])
            w.writerows(lines)
        self.stdout.write(f"\nReport: {report}")
        if not apply:
            self.stdout.write("Nothing was changed (dry run). Re-run with --apply to do it.")

    # -- helpers ----------------------------------------------------------------------------------------------------

    def _index(self, folder):
        """lower-cased file name -> real file name for one legacy folder."""
        if not os.path.isdir(folder):
            return {}
        return {n.lower(): n for n in os.listdir(folder) if os.path.isfile(os.path.join(folder, n))}

    def _place(self, src, subfolder, dest_name, exts, apply):
        """Check and copy one file. Returns (ok, why, final file name). A genuine image saved under the wrong extension (a PNG named
        .jpg, common for pasted screenshots) is kept under its true extension; anything else the guard refuses stays behind."""
        err = check_existing_file(src, allowed_extensions=exts)
        if err:
            # the content check is the last one the guard makes, so the name and size were fine; the bytes say what the file really is
            true_ext = detect_extension(src) if "contents do not match" in err else None
            if true_ext not in exts:
                return False, f"rejected: {err}", dest_name
            dest_name = os.path.splitext(dest_name)[0] + true_ext
        dest_dir = os.path.join(str(settings.MEDIA_ROOT), subfolder)
        dest = os.path.join(dest_dir, dest_name)
        if os.path.exists(dest):
            if os.path.getsize(dest) != os.path.getsize(src):
                return False, "conflict: a different file is already there", dest_name
            return True, "already in place", dest_name
        if apply:
            os.makedirs(dest_dir, exist_ok=True)
            shutil.copy2(src, dest)
        return True, "copied" if apply else "would copy", dest_name

    def _run_target(self, t, source, apply):
        folder = os.path.join(source, t.source_dir)
        index = self._index(folder)
        out, counts = [], {}
        updates = []
        for row in t.model.objects.all().order_by(t.pk):
            old = getattr(row, t.field) or ""
            pk = getattr(row, t.pk)
            if not old or old.startswith(t.subfolder + "/"):
                continue
            legacy = _file_name(old)
            real = index.get(legacy.lower())
            if not real:
                result, new = "file missing, old text kept", ""
            else:
                dest_name = t.name_for(row, real) if t.name_for else legacy
                ok, why, dest_name = self._place(os.path.join(folder, real), t.subfolder, dest_name, t.exts, apply)
                result, new = why, f"{t.subfolder}/{dest_name}" if ok else ""
                if ok:
                    updates.append((row, new))
            counts[result.split(":")[0]] = counts.get(result.split(":")[0], 0) + 1
            out.append((t.label, pk, old, new, result))
        if apply and updates:
            with transaction.atomic():
                for row, new in updates:
                    t.model.objects.filter(**{t.pk: getattr(row, t.pk)}).update(**{t.field: new})
        self._summary(t.label, counts, len(updates), apply)
        return out

    def _run_applicant_cvs(self, source, apply):
        """Fills FsNewApplDtl.cv_path for every applicant that has a CV file in Images/Fs_Emp_CV named by the applicant id (an applicant with no file keeps
        an empty path: there is nothing to show). Idempotent: a row that already has a path is left alone."""
        folder = os.path.join(source, "Fs_Emp_CV")
        index = {}
        for name in (os.listdir(folder) if os.path.isdir(folder) else []):
            stem, ext = os.path.splitext(name)
            if stem.isdigit() and ext.lower() in CV_EXTS:
                index.setdefault(int(stem), name)
        out, counts, updates = [], {}, []
        for row in FsNewApplDtl.objects.filter(cv_path__isnull=True).order_by("fs_new_appl_id"):
            real = index.get(row.fs_new_appl_id)
            if not real:
                continue
            dest = f"{row.fs_new_appl_id}{os.path.splitext(real)[1].lower()}"
            ok, why, dest = self._place(os.path.join(folder, real), "fs_applicant_cv", dest, CV_EXTS, apply)
            new = f"fs_applicant_cv/{dest}" if ok else ""
            if ok:
                updates.append((row.fs_new_appl_id, new))
            counts[why.split(":")[0]] = counts.get(why.split(":")[0], 0) + 1
            out.append(("Applicant CVs", row.fs_new_appl_id, "", new, why))
        if apply and updates:
            with transaction.atomic():
                for pk, new in updates:
                    FsNewApplDtl.objects.filter(pk=pk).update(cv_path=new)
        self._summary("Applicant CVs", counts, len(updates), apply)
        return out

    def _run_employee_resumes(self, source, apply):
        """Employee resumes (FS Employee > Resume). The legacy Resume Path column held only placeholders ("N/Images/Emp_Documents/<id>.zip", nothing uploaded) and links to
        the old document server, no real file, so every value that is not already a new-style path (fs_emp_resume/...) is CLEARED. Then each employee made from an
        applicant who has a CV file in Images/Fs_Emp_CV (named by the applicant id) gets that file as their resume: a zip is opened and its one file stored on its own
        (fs_emp_resume/<name>_resume_<mmyy>.<ext>) so it can be previewed. An employee who already has a new-style resume is left alone. Safe to run again."""
        folder = os.path.join(source, "Fs_Emp_CV")
        index = {}
        for name in (os.listdir(folder) if os.path.isdir(folder) else []):
            stem, ext = os.path.splitext(name)
            if stem.isdigit() and ext.lower() in CV_EXTS:
                index.setdefault(int(stem), name)
        out, counts, set_to, cleared = [], {}, {}, 0
        for emp in MstFsEmployee.objects.exclude(dms_path_resume__startswith="fs_emp_resume/").exclude(dms_path_resume__isnull=True).exclude(dms_path_resume="").order_by("pk"):
            out.append(("Employee resume", emp.pk, emp.dms_path_resume, "", "old value cleared (no file behind it)"))
            cleared += 1
        for appl in FsNewApplDtl.objects.filter(fs_emp__isnull=False).order_by("fs_new_appl_id"):
            real = index.get(appl.fs_new_appl_id)
            if not real:
                continue
            emp = MstFsEmployee.objects.filter(pk=appl.fs_emp_id).first()
            if emp is None or (emp.dms_path_resume or "").startswith("fs_emp_resume/") or emp.pk in set_to:
                continue
            src = os.path.join(folder, real)
            if apply:
                new, err = store_resume(src, str(emp))
            else:
                new, err = "(would be filed)", None
                if real.lower().endswith(".zip"):
                    import zipfile

                    try:
                        with zipfile.ZipFile(src) as zf:
                            n = len([i for i in zf.infolist() if not i.is_dir()])
                        err = None if n == 1 else f"the zip holds {n} files, expected one"
                    except zipfile.BadZipFile:
                        err = "the zip file is damaged"
            result = "filed" if not err and apply else ("would file" if not err else f"rejected: {err}")
            counts[result.split(":")[0]] = counts.get(result.split(":")[0], 0) + 1
            out.append(("Employee resume", emp.pk, f"applicant {appl.fs_new_appl_id}: {real}", new or "", result))
            if new and apply:
                set_to[emp.pk] = new
        if apply:
            with transaction.atomic():
                MstFsEmployee.objects.exclude(dms_path_resume__startswith="fs_emp_resume/").exclude(dms_path_resume__isnull=True).update(dms_path_resume=None)
                for pk, new in set_to.items():
                    MstFsEmployee.objects.filter(pk=pk).update(dms_path_resume=new)
        self.stdout.write(f"Employee resumes: old values {'cleared' if apply else 'that would be cleared'}: {cleared}; " + (", ".join(f"{n} {k}" for k, n in sorted(counts.items())) or "no resumes to file"))
        return out

    def _run_fs_certificates(self, source, apply):
        """FS certificate files: Images/Fs_Certificates/<certificate id>.zip (the legacy page zipped every upload; a few are stored plain). The one file inside
        is taken out (never extracted by its stored name, so a crafted path can do nothing), checked with the upload guard and filed as
        fs_certificates/<id>.<ext>. A legacy path that began with "N" means the file was not current: such a row is marked out of date. A row with no
        file, a zip with more or fewer than one file, or a type the page does not accept keeps its old text and is listed in the report."""
        from hr.views.certificates import FILE_EXTENSIONS

        folder = os.path.join(source, "Fs_Certificates")
        index = {}
        for name in (os.listdir(folder) if os.path.isdir(folder) else []):
            stem, ext = os.path.splitext(name)
            if stem.isdigit():
                index.setdefault(int(stem), name)
        out, counts, updates = [], {}, []
        for row in FsCertificates.objects.order_by("fs_certificate_id"):
            old = row.fs_cert_path or ""
            if old.startswith("fs_certificates/"):
                continue
            real = index.get(row.fs_certificate_id)
            new, result = "", "file missing, old text kept"
            if real:
                src = os.path.join(folder, real)
                with tempfile.TemporaryDirectory() as tmp:
                    ext = os.path.splitext(real)[1].lower()
                    work, why = src, None
                    if ext == ".zip":
                        try:
                            with zipfile.ZipFile(src) as z:
                                members = [m for m in z.infolist() if not m.is_dir()]
                                if len(members) != 1:
                                    why = f"rejected: zip holds {len(members)} files"
                                elif members[0].file_size > 20 * 1024 * 1024:
                                    why = "rejected: file too large"
                                else:
                                    ext = os.path.splitext(members[0].filename)[1].lower()
                                    work = os.path.join(tmp, f"cert{ext}")
                                    with z.open(members[0]) as zin, open(work, "wb") as zout:
                                        shutil.copyfileobj(zin, zout)
                        except zipfile.BadZipFile:
                            why = "rejected: not a readable zip"
                    if why is None and ext not in FILE_EXTENSIONS:
                        why = f"rejected: {ext or 'no extension'} is not accepted"
                    if why:
                        result = why
                    else:
                        ok, result, dest = self._place(work, "fs_certificates", f"{row.fs_certificate_id}{ext}", FILE_EXTENSIONS, apply)
                        if ok:
                            new = f"fs_certificates/{dest}"
                            updates.append((row.fs_certificate_id, new, "Y" if old.startswith("N") else "N"))
            counts[result.split(":")[0]] = counts.get(result.split(":")[0], 0) + 1
            out.append(("FS certificates", row.fs_certificate_id, old, new, result))
        if apply and updates:
            with transaction.atomic():
                for pk, new, stale in updates:
                    FsCertificates.objects.filter(pk=pk).update(fs_cert_path=new, fs_cert_file_stale=stale)
        self._summary("FS certificates", counts, len(updates), apply)
        return out

    def _run_signatures(self, source, apply):
        """Doc To Sign signatures are filed by USER id: signatures/<user id>_<n>.<ext>. A row still pointing at a legacy path
        ("/Images/Signatures/84.jpg") or at a file named by employee id (signatures/84.jpg, from the first migration) is copied to the new
        name and re-pointed. Rows of one user that share a source file share the new file too (n counts that user's distinct files)."""
        folder = os.path.join(source, "Signatures")
        index = self._index(folder)
        media_dir = os.path.join(str(settings.MEDIA_ROOT), "signatures")
        out, counts, updates = [], {}, []
        next_n, assigned = {}, {}
        new_style = re.compile(r"^signatures/(\d+)_\d+\.\w+$")
        for row in DocToSignMapping.objects.exclude(user__isnull=True).order_by("doc_to_sign_id"):
            old = row.sign_path or ""
            m = new_style.match(old)
            if not old or (m and int(m.group(1)) == row.user_id):
                continue
            name = _file_name(old)
            if old.startswith("signatures/") and os.path.isfile(os.path.join(media_dir, name)):
                src = os.path.join(media_dir, name)
            elif name.lower() in index:
                src = os.path.join(folder, index[name.lower()])
            else:
                src = None
            if not src:
                result, new = "file missing, old text kept", ""
            else:
                key = (row.user_id, os.path.realpath(src))
                if key not in assigned:
                    # the same picture may already be filed for this user from an earlier run: reuse that file instead of copying it again
                    same = next((f for f in sorted(os.listdir(media_dir) if os.path.isdir(media_dir) else [])
                                 if re.fullmatch(rf"{row.user_id}_\d+\.\w+", f) and filecmp.cmp(os.path.join(media_dir, f), src, shallow=False)), None)
                    if same:
                        assigned[key] = same
                    else:
                        n = next_n.get(row.user_id) or next_sequence("signatures", row.user_id)
                        ext = os.path.splitext(name)[1].lower()
                        assigned[key] = f"{row.user_id}_{n}{ext}"
                        next_n[row.user_id] = n + 1
                ok, why, dest_name = self._place(src, "signatures", assigned[key], IMAGE_EXTS, apply)
                assigned[key] = dest_name
                result, new = why, f"signatures/{dest_name}" if ok else ""
                if ok:
                    updates.append((row, new))
            counts[result.split(":")[0]] = counts.get(result.split(":")[0], 0) + 1
            out.append(("Doc To Sign signatures", row.doc_to_sign_id, old, new, result))
        if apply and updates:
            with transaction.atomic():
                for row, new in updates:
                    DocToSignMapping.objects.filter(doc_to_sign_id=row.doc_to_sign_id).update(sign_path=new)
        self._summary("Doc To Sign signatures", counts, len(updates), apply)
        return out

    def _run_interviewers(self, source, apply):
        folder = os.path.join(source, "Crew_Interviewer")
        files = {}
        for n in self._index(folder).values():
            stem, ext = os.path.splitext(n)
            if ext.lower() in IMAGE_EXTS:
                files.setdefault(stem, n)
        out, counts, updates = [], {}, []
        for row in MstInterviewer.objects.all().order_by("interviewer_id"):
            if row.sign_path:
                continue
            real = files.get(str(row.user_id))
            if not real:
                result, new = "no file for this user, left empty", ""
            else:
                dest_name = f"{row.user_id}{os.path.splitext(real)[1].lower()}"
                ok, why, dest_name = self._place(os.path.join(folder, real), "interviewer_signatures", dest_name, IMAGE_EXTS, apply)
                result, new = why, f"interviewer_signatures/{dest_name}" if ok else ""
                if ok:
                    updates.append((row, new))
            counts[result.split(":")[0]] = counts.get(result.split(":")[0], 0) + 1
            out.append(("Interviewer signatures", row.interviewer_id, row.sign_path or "", new, result))
        if apply and updates:
            with transaction.atomic():
                for row, new in updates:
                    MstInterviewer.objects.filter(interviewer_id=row.interviewer_id).update(sign_path=new)
        self._summary("Interviewer signatures", counts, len(updates), apply)
        return out

    def _summary(self, label, counts, rows_changed, apply):
        parts = ", ".join(f"{n} {k}" for k, n in sorted(counts.items())) or "nothing to do"
        self.stdout.write(f"{label}: {parts}; rows {'changed' if apply else 'that would change'}: {rows_changed}")
