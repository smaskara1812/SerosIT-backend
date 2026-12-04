"""The public offer letter page's routes, served under /api/public/offer/ (no sign-in). Nothing else may be added here without the same care:
see hr/public_offer_views.py."""

from django.urls import path

from hr import public_offer_views as v

urlpatterns = [
    path("start/", v.Start.as_view()),
    path("send-code/", v.SendCode.as_view()),
    path("verify/", v.Verify.as_view()),
    path("load/", v.Load.as_view()),
    path("pdf/", v.LetterPdf.as_view()),
    path("accept/", v.Accept.as_view()),
    path("decline/", v.Decline.as_view()),
    path("terms/", v.Terms.as_view()),
]
