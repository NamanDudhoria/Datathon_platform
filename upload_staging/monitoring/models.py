from django.conf import settings
from django.db import models


class FocusEvent(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    occurred_at = models.DateTimeField(auto_now_add=True)
    is_focused = models.BooleanField(default=True)
    metadata = models.JSONField(default=dict, blank=True)


class SuspiciousActivity(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    reason = models.TextField()
    resolved = models.BooleanField(default=False)
