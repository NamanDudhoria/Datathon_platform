from django.conf import settings
from django.db import models

from events.models import Event, Team
from flags.models import Flag


class Submission(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        RUNNING = "running", "Running"
        SUCCEEDED = "succeeded", "Succeeded"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True)
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    submitted_at = models.DateTimeField(auto_now_add=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    notebook_path = models.CharField(max_length=512)
    score = models.FloatField(null=True, blank=True)
    logs = models.TextField(blank=True)
    flags_unlocked = models.ManyToManyField(Flag, blank=True)


class ExecutionTrace(models.Model):
    submission = models.ForeignKey(Submission, on_delete=models.CASCADE, related_name="traces")
    created_at = models.DateTimeField(auto_now_add=True)
    payload = models.JSONField(default=dict, blank=True)
