from django.contrib import admin

from .models import IPRange, AccessLog, SessionLog


@admin.register(AccessLog)
class AccessLogAdmin(admin.ModelAdmin):
    list_display = ["user", "created_at", "path", "ip_address", "user_agent_short"]
    list_filter = ["created_at"]
    search_fields = ["user__username", "user__email", "path", "ip_address"]
    readonly_fields = ["user", "ip_address", "user_agent", "path", "created_at"]
    date_hierarchy = "created_at"
    ordering = ["-created_at"]

    def user_agent_short(self, obj):
        ua = (obj.user_agent or "")[:60]
        return ua + ("…" if len(obj.user_agent or "") > 60 else "")

    user_agent_short.short_description = "User agent"

    def has_add_permission(self, request):
        return False


@admin.register(IPRange)
class IPRangeAdmin(admin.ModelAdmin):
    list_display = ["label", "cidr", "is_active"]


@admin.register(SessionLog)
class SessionLogAdmin(admin.ModelAdmin):
    list_display = ["user", "ip_address", "login_at", "logout_at", "session_key"]
    list_filter = ["login_at"]
    search_fields = ["user__username", "user__email", "session_key"]
    readonly_fields = ["user", "ip_address", "login_at", "logout_at", "session_key"]
    date_hierarchy = "login_at"
