from django.db import models

from events.models import Event


class Dataset(models.Model):
    class DatasetType(models.TextChoices):
        PRACTICE = "practice", "Practice"
        FINAL = "final", "Final"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="datasets")
    name = models.CharField(max_length=255)
    dataset_type = models.CharField(max_length=16, choices=DatasetType.choices, default=DatasetType.PRACTICE)
    version = models.PositiveIntegerField(default=1)
    file_path = models.CharField(max_length=512)
    visible_from = models.DateTimeField(null=True, blank=True)
    visible_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    def __str__(self) -> str:
        return f"{self.name} v{self.version}"
