from django.conf import settings
from django.db import models

from events.models import Event, Team


class LeaderboardEntry(models.Model):
    event = models.ForeignKey(Event, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    flags_completed = models.PositiveIntegerField(default=0)
    last_submission_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("event", "user")
