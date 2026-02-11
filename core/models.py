from django.db import models


class PlatformSettings(models.Model):
    singleton_id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    platform_enabled = models.BooleanField(default=True)
    emergency_unlock = models.BooleanField(default=False)
    enforce_geo = models.BooleanField(default=False)
    enforce_ip_allowlist = models.BooleanField(default=True)
    max_tab_switches = models.PositiveIntegerField(default=3)
    warning_tab_switches = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return "Platform Settings"
