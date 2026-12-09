"""The public pages (candidate data form, offer acceptance) have no sign-in, so the signed-in gate (core/jwt_auth.py) never sees them. While a downtime is
active they answer 503 with the same message. Everything else is left to the gate."""

from django.http import JsonResponse

from . import downtime

PUBLIC_PREFIXES = ("/api/public/",)


class DowntimeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path.startswith(PUBLIC_PREFIXES):
            d = downtime.active()
            if d is not None:
                return JsonResponse(downtime.refusal(d), status=503)
        return self.get_response(request)
