from __future__ import annotations

import ipaddress
from typing import Iterable

from django.http import HttpResponseForbidden
from django.shortcuts import redirect
from django.utils import timezone
from django.contrib.auth import logout

from core.datathon_schedule import datathon_ended
from core.models import PlatformSettings
from events.models import Event

from .models import IPRange, AccessLog


# Paths allowed when datathon has ended (lock); staff need /admin/ and /accounts/login/; health for load balancers
EVENT_ENDED_ALLOWED_PREFIXES = ("/event-ended/", "/accounts/logout/", "/admin/", "/accounts/login", "/health/")


class EventWindowMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if request.user.is_authenticated:
            AccessLog.objects.create(
                user=request.user,
                ip_address=get_client_ip(request),
                user_agent=request.META.get("HTTP_USER_AGENT", ""),
                path=request.path,
            )
        return response

    def process_view(self, request, view_func, view_args, view_kwargs):
        settings = PlatformSettings.objects.first()
        if not settings:
            return None

        if not settings.platform_enabled and not settings.emergency_unlock:
            return HttpResponseForbidden("Platform disabled.")

        # At 7 PM IST: auto-logout everyone and lock platform (no re-entry until emergency unlock)
        if datathon_ended() and not getattr(settings, "emergency_unlock", False):
            if any(request.path.startswith(p) for p in EVENT_ENDED_ALLOWED_PREFIXES):
                return None
            if request.user.is_authenticated:
                logout(request)
            return redirect("/event-ended/")

        if request.user.is_authenticated:
            if getattr(request.user, "is_locked", False):
                logout(request)
                return redirect("/accounts/login/?locked=1")
            if hasattr(request.user, "can_access_platform") and not request.user.can_access_platform():
                return HttpResponseForbidden("Account restricted.")

        active_event = Event.objects.filter(is_active=True).order_by("-start_at").first()
        if not active_event:
            return None

        now = timezone.now()
        if not (active_event.start_at <= now <= active_event.end_at) and not settings.emergency_unlock:
            return HttpResponseForbidden("Event window closed.")
        return None


class IPAllowlistMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        settings = PlatformSettings.objects.first()
        if not settings or not settings.enforce_ip_allowlist:
            return None
        ip_address = get_client_ip(request)
        if not ip_address:
            return HttpResponseForbidden("Access denied.")
        allowed = ip_in_allowlist(ip_address, IPRange.objects.filter(is_active=True))
        if not allowed:
            return HttpResponseForbidden("IP not allowed.")
        return None


def ip_in_allowlist(ip_address: str, ranges: Iterable[IPRange]) -> bool:
    try:
        ip = ipaddress.ip_address(ip_address)
    except ValueError:
        return False
    for ip_range in ranges:
        try:
            network = ipaddress.ip_network(ip_range.cidr, strict=False)
        except ValueError:
            continue
        if ip in network:
            return True
    return False


def get_client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "")
