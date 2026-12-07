"""Planned leavers: an active user whose leaving date (the last day) has passed is switched to Inactive. Run by the scheduler tick (core/scheduler.py) and
safe to run any number of times. The leaving date is kept; the history log records each switch as the system."""

import logging

from django.utils import timezone

from .models import MstUser

log = logging.getLogger("seros.scheduler")


def expire_leavers(today=None):
    today = today or timezone.now().date()
    rows = MstUser.objects.filter(user_active="Y", user_to__isnull=False, user_to__lt=today)
    ids = list(rows.values_list("user_login_id", flat=True))
    if ids:
        rows.update(user_active="N", mod_dt=timezone.now())
        log.info("planned leavers switched to Inactive: %s", ", ".join(ids))
    return {"deactivated": len(ids)}
