from django.conf import settings
from django.db import models


class IPRange(models.Model):
    label = models.CharField(max_length=255)
    cidr = models.CharField(max_length=64, help_text="CIDR notation, e.g. 192.168.0.0/24")
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.label} ({self.cidr})"


class AccessLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    ip_address = models.GenericIPAddressField()
    user_agent = models.TextField(blank=True)
    path = models.CharField(max_length=512)
    created_at = models.DateTimeField(auto_now_add=True)


class SessionLog(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    ip_address = models.GenericIPAddressField()
    login_at = models.DateTimeField()
    logout_at = models.DateTimeField(null=True, blank=True)
    session_key = models.CharField(max_length=128, unique=True)
