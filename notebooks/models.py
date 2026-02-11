from django.conf import settings
from django.db import models

from events.models import Event, Team


class NotebookSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    started_at = models.DateTimeField(auto_now_add=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    container_id = models.CharField(max_length=128, blank=True)
    status = models.CharField(max_length=32, default="running")


class TeamNotebook(models.Model):
    """One .ipynb per team; file on disk + content in DB for in-app collaboration."""
    team = models.OneToOneField(Team, on_delete=models.CASCADE, related_name="notebook")
    file_path = models.CharField(max_length=512, blank=True)
    content = models.JSONField(default=dict, blank=True)  # Jupyter notebook JSON for editing
    updated_at = models.DateTimeField(auto_now=True)


class NotebookPresence(models.Model):
    """Who is currently editing which cell (for in-app collaboration)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE)
    cell_id = models.CharField(max_length=64, blank=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("user", "team")]
        verbose_name_plural = "Notebook presences"
