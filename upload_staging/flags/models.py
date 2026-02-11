from django.conf import settings
from django.db import models

from datasets.models import Dataset
from events.models import Event, Team

# Canonical flag codes for the 9 datathon flags (used by validators)
FLAG_CODES = [
    "problem_statement",      # 1 - LLM-scored
    "data_cleaning",         # 2
    "baseline_signal",       # 3
    "transactional_gain",    # 4
    "behavioral_heterogeneity",  # 5
    "temporal_awareness",    # 6
    "segment_sensitivity",  # 7
    "robustness",            # 8
    "key_insight",           # 9
]


class Flag(models.Model):
    class ValidationType(models.TextChoices):
        OUTPUT_MATCH = "output_match", "Output Match"
        METRIC_THRESHOLD = "metric_threshold", "Metric Threshold"
        CUSTOM = "custom", "Custom"

    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="flags")
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="flags", null=True, blank=True)
    code = models.CharField(max_length=64, help_text="e.g. problem_statement, data_cleaning")
    name = models.CharField(max_length=255)
    order = models.PositiveIntegerField(default=1)
    validation_type = models.CharField(max_length=32, choices=ValidationType.choices)
    config = models.JSONField(default=dict, blank=True)  # thresholds, rubric, etc.
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = [("event", "code")]

    def __str__(self) -> str:
        return self.name


class FlagProgress(models.Model):
    flag = models.ForeignKey(Flag, on_delete=models.CASCADE)
    participant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("flag", "participant")]


class FlagSubmission(models.Model):
    """Per-flag submission payload and evaluation result."""
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        PASSED = "passed", "Passed"
        FAILED = "failed", "Failed"

    flag = models.ForeignKey(Flag, on_delete=models.CASCADE, related_name="submissions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    team = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, blank=True)
    payload = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING)
    score = models.FloatField(null=True, blank=True)
    feedback = models.TextField(blank=True)
    evaluated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
