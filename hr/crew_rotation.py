"""Crew Group Rotation (legacy page frmCrew_Grp_Rotation, procedure Prc_Crew_Grp_Rotation): when a crew group is on the rig and when it is off.

One rotation row = one group on the rig from `on` to `off`, one hitch later. The group it hands over to (the relieving group) is on the rig from that
off date for one hitch, so a pair of groups takes turns:

    group      on 02/03 ... off 23/03     on 13/04 ... off 04/05
    relieving            on 23/03 ... off 13/04     on 04/05 ... off 25/05

Both groups get their own rows (each names the other as its relieving group). The shift split (DON, NON, DOF, NOF: day on, night on, day off, night off)
is worked out from the dates when shown and is not stored: legacy stored it in Crew_Group_Shift_Dtl, which is not carried over.

This module holds the date maths and the rules; the page's endpoints are in hr/views/crew_rotation.py.
"""

from datetime import date, timedelta

RUNNING_OUT_DAYS = 60  # a pair whose dates end within this many days is flagged on the Pairs view
MAX_ROTATIONS = 60  # per generation: about six years at a 21 day hitch


def schedule(first_on, hitch, count):
    """[(on, off), ...] for one group: it goes on at `first_on`, off one hitch later, and is next on one hitch after that."""
    rows = []
    on = first_on
    for _ in range(count):
        off = on + timedelta(days=hitch)
        rows.append((on, off))
        on = off + timedelta(days=hitch)
    return rows


def pair_schedules(first_on, hitch, count):
    """(group rows, relieving group rows): the relieving group takes over the day the group comes off."""
    return schedule(first_on, hitch, count), schedule(first_on + timedelta(days=hitch), hitch, count)


def _half(start, days, first_code, second_code):
    first = (days + 1) // 2  # the first half takes the extra day of an odd period
    rows = []
    if first:
        rows.append((start, start + timedelta(days=first - 1), first_code))
    if days - first:
        rows.append((start + timedelta(days=first), start + timedelta(days=days - 1), second_code))
    return rows


def shifts(on, off):
    """The shift split of one rotation: [(from, to, code)]. On the rig from `on` for a hitch (day then night shift), then a hitch off (day then night off)."""
    hitch = (off - on).days
    return _half(on, hitch, "DON", "NON") + _half(off, hitch, "DOF", "NOF")


def overlaps(a_on, a_off, b_on, b_off):
    return a_on < b_off and b_on < a_off


def iso(d):
    return d.isoformat() if isinstance(d, date) else d
