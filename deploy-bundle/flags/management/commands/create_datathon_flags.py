"""
Create the 9 datathon flags for the active event.
Run after creating an event: python manage.py create_datathon_flags
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from events.models import Event
from flags.models import FLAG_CODES, Flag


# Pass cutoff 7.5: score >= 7.5 unlocks the flag; AI/generic answers must not pass
DEFAULT_FLAGS = [
    ("problem_statement", "Flag 1 — Problem Statement Quality", {"min_score": 7.5, "max_words": 500}),
    ("data_cleaning", "Flag 2 — Data Cleaning & Model Readiness", {"min_score": 7.5, "min_columns": 2}),
    ("baseline_signal", "Flag 3 — Baseline Signal Establishment", {"min_score": 7.5, "random_baseline": 0.5, "epsilon": 0.05}),
    ("transactional_gain", "Flag 4 — Transactional Information Gain", {"min_score": 7.5, "threshold": 0.02}),
    ("behavioral_heterogeneity", "Flag 5 — Behavioral Heterogeneity Capture", {"min_score": 7.5, "minimum_variance": 0.01, "min_vector_length": 10}),
    ("temporal_awareness", "Flag 6 — Temporal Awareness", {"min_score": 7.5, "delta": 0.01}),
    ("segment_sensitivity", "Flag 7 — Segment Sensitivity", {"min_score": 7.5, "delta": 0.02}),
    ("robustness", "Flag 8 — Robustness & Stability", {"min_score": 7.5, "tolerance": 0.05}),
    ("key_insight", "Flag 9 — Key Data Insight (Capstone)", {"min_score": 7.5, "max_words": 200, "threshold": 0.0}),
]


class Command(BaseCommand):
    help = "Create the 9 datathon flags for the active event."

    def handle(self, *args, **options):
        event = Event.objects.filter(is_active=True).order_by("-start_at").first()
        if not event:
            self.stderr.write(
                self.style.ERROR(
                    "No active event. Run: python manage.py ensure_datathon_event "
                    "(creates the single Datathon event for 7 Feb 2026, 9 AM–7 PM IST)."
                )
            )
            return
        with transaction.atomic():
            for i, (code, name, config) in enumerate(DEFAULT_FLAGS, start=1):
                flag, created = Flag.objects.update_or_create(
                    event=event,
                    code=code,
                    defaults={
                        "name": name,
                        "order": i,
                        "validation_type": "custom",
                        "config": config,
                        "is_active": True,
                    },
                )
                if created:
                    self.stdout.write(f"Created: {code}")
                else:
                    self.stdout.write(f"Updated: {code}")
        self.stdout.write(self.style.SUCCESS(f"Done. Flags for event '{event.name}'."))
