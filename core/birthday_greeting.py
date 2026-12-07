"""The birthday celebration a person sees the first time they open the home page on their birthday.

The birthday is the person's own date of birth on their user record (Mst_User.date_of_birth); it is not the Birthday Mailer's list.
The page asks once, with a POST, and the answer is yes at most once a year: asking is what records that the greeting was shown, so a second
tab, a second device or a reload gets "no". A 29 February birthday is celebrated on 28 February in a year that has no 29th.
"""

import calendar

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import MstUser, UserBirthdayGreeting, UserProfile


def is_birthday(dob, today):
    """True when `today` is the day and month of `dob` (29 February falls on 28 February in a non-leap year)."""
    if not dob:
        return False
    if dob.month == 2 and dob.day == 29 and not calendar.isleap(today.year):
        return today.month == 2 and today.day == 28
    return (dob.month, dob.day) == (today.month, today.day)


def first_name(full):
    parts = (full or "").split()
    return parts[0].title() if parts else ""


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def claim_birthday_greeting(request):
    """{show: true, name} the first time this year the signed-in person asks on their birthday; {show: false} every other time."""
    today = timezone.now().date()
    profile = UserProfile.objects.filter(user_login_id=request.user.username).first()
    user = MstUser.objects.filter(pk=profile.user_id).first() if profile else None
    if not user or not is_birthday(user.date_of_birth, today):
        return Response({"show": False})
    try:
        with transaction.atomic():
            UserBirthdayGreeting.objects.create(user_id=user.user_id, greeting_year=today.year, shown_at=timezone.now())
    except IntegrityError:
        return Response({"show": False})
    return Response({"show": True, "name": first_name(user.user_name) or "friend"})
