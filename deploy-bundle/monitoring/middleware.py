import threading
import time

from django.utils import timezone

from access_control.models import SessionLog

# Throttle: at most one SessionLog get_or_create per session per 5 minutes
_SESSION_AUDIT_LAST: dict = {}
_SESSION_AUDIT_THROTTLE = 300  # seconds
_SESSION_AUDIT_MAX_ENTRIES = 2000  # Cap to avoid unbounded memory growth
_SESSION_AUDIT_LOCK = threading.Lock()


class SessionAuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.user.is_authenticated:
            session_key = request.session.session_key
            if session_key:
                now = time.monotonic()
                with _SESSION_AUDIT_LOCK:
                    if len(_SESSION_AUDIT_LAST) > _SESSION_AUDIT_MAX_ENTRIES:
                        _SESSION_AUDIT_LAST.clear()
                    last = _SESSION_AUDIT_LAST.get(session_key, 0)
                    if now - last >= _SESSION_AUDIT_THROTTLE:
                        _SESSION_AUDIT_LAST[session_key] = now
                        try:
                            SessionLog.objects.get_or_create(
                                session_key=session_key,
                                defaults={
                                    "user": request.user,
                                    "ip_address": request.META.get("REMOTE_ADDR", ""),
                                    "login_at": timezone.now(),
                                },
                            )
                        except Exception:
                            pass
        return response
