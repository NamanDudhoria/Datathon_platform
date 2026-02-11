from django.utils import timezone

from access_control.models import SessionLog


class SessionAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.user.is_authenticated:
            session_key = request.session.session_key
            if session_key:
                SessionLog.objects.get_or_create(
                    session_key=session_key,
                    defaults={
                        "user": request.user,
                        "ip_address": request.META.get("REMOTE_ADDR", ""),
                        "login_at": timezone.now(),
                    },
                )
        return response
