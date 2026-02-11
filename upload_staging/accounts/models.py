from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "Admin"
        MODERATOR = "moderator", "Moderator"
        JUDGE = "judge", "Judge"
        PARTICIPANT = "participant", "Participant"

    role = models.CharField(max_length=32, choices=Role.choices, default=Role.PARTICIPANT)
    is_approved = models.BooleanField(default=False)
    is_locked = models.BooleanField(default=False)
    is_disqualified = models.BooleanField(default=False)

    def can_access_platform(self) -> bool:
        return self.is_active and self.is_approved and not self.is_locked and not self.is_disqualified
