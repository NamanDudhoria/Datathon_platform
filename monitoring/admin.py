from django.contrib import admin

from .models import FocusEvent, SuspiciousActivity


@admin.register(FocusEvent)
class FocusEventAdmin(admin.ModelAdmin):
    list_display = ["user", "occurred_at", "is_focused", "page_display", "next_request_display", "metadata_preview"]
    list_filter = ["is_focused", "occurred_at"]
    search_fields = ["user__username", "user__email"]
    readonly_fields = ["user", "occurred_at", "is_focused", "metadata"]
    date_hierarchy = "occurred_at"
    ordering = ["-occurred_at"]

    def page_display(self, obj):
        url = (obj.metadata or {}).get("page_url") or ""
        if not url:
            return "—"
        from django.urls import reverse
        try:
            path = "/" + url.split("/", 3)[-1] if "://" in url else url
        except Exception:
            path = url
        return path[:80] + ("…" if len(path) > 80 else "")

    page_display.short_description = "Page when switched"

    def metadata_preview(self, obj):
        if not obj.metadata:
            return "—"
        import json
        try:
            s = json.dumps(obj.metadata)[:120]
            return s + ("…" if len(json.dumps(obj.metadata)) > 120 else "")
        except Exception:
            return str(obj.metadata)[:120]

    metadata_preview.short_description = "Metadata"

    def has_add_permission(self, request):
        return False

    def next_request_display(self, obj):
        """For focus-lost events: show the next request (path) when user came back."""
        if obj.is_focused:
            return "—"
        from access_control.models import AccessLog
        next_log = (
            AccessLog.objects.filter(user=obj.user, created_at__gt=obj.occurred_at)
            .order_by("created_at")
            .first()
        )
        if not next_log:
            return "—"
        return "{} → {}".format(next_log.created_at.strftime("%H:%M:%S"), (next_log.path or "")[:60])

    next_request_display.short_description = "Next request after return"


@admin.register(SuspiciousActivity)
class SuspiciousActivityAdmin(admin.ModelAdmin):
    list_display = ["user", "created_at", "reason", "resolved"]
    list_filter = ["resolved", "created_at"]
    search_fields = ["user__username", "user__email", "reason"]
