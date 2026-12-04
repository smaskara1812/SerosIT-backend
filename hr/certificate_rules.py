"""Legacy trigger TRG_FS_CERTIFICATES_INS_NEW_REC on Fs_Certificates: when a certificate is added, the same employee's older rows of the SAME certificate that have
already expired (valid-until set and before today) become inactive. The new row itself, rows still valid and rows with no valid-until are left alone.
Call it after every insert of a certificate row (the page, and the copy made for a re-hire)."""

from datetime import date

from .models import FsCertificates


def deactivate_expired_older(emp_id, cert_id, new_pk):
    """Returns how many rows were made inactive."""
    return (
        FsCertificates.objects.filter(fs_emp_id=emp_id, cert_id=cert_id, fs_cert_valid_till__isnull=False, fs_cert_valid_till__lt=date.today())
        .exclude(pk=new_pk).exclude(fs_cert_active="N")
        .update(fs_cert_active="N")
    )
