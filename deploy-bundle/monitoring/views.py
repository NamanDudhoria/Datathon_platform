import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.views.decorators.http import require_POST

from .models import FocusEvent
from core.models import PlatformSettings


@login_required
@require_POST
def focus_event(request):
    """Log focus events only. Tab-switch lockout and warnings are disabled; use Colab for coding."""
    payload = json.loads(request.body.decode("utf-8") or "{}")
    is_focused = payload.get("is_focused", True)
    FocusEvent.objects.create(user=request.user, is_focused=is_focused, metadata=payload)
    settings = PlatformSettings.objects.first()
    return JsonResponse({
        "ok": True,
        "warning": False,
        "locked": False,
        "switches": 0,
        "max_switches": getattr(settings, "max_tab_switches", None),
        "warning_threshold": None,
    })
