"""
Ensure the single Datathon event exists: 7 Feb 2026, 9:00 AM–7:00 PM IST.
Run once to bootstrap the platform (no organiser; pure datathon).
  python manage.py ensure_datathon_event
"""
from django.core.management.base import BaseCommand

from core.datathon_schedule import get_end_utc, get_release_utc
from events.models import Event


class Command(BaseCommand):
    help = "Ensure the single Datathon event exists (7 Feb 2026, 9:00 AM–7:00 PM IST)."

    def handle(self, *args, **options):
        start_at = get_release_utc()
        end_at = get_end_utc()
        event, created = Event.objects.update_or_create(
            slug="datathon",
            defaults={
                "name": "Datathon",
                "start_at": start_at,
                "end_at": end_at,
                "is_active": True,
            },
        )
        if created:
            self.stdout.write(self.style.SUCCESS(f"Created event: {event.name} ({event.slug})"))
        else:
            self.stdout.write(f"Event already exists: {event.name} ({event.slug})")
        self.stdout.write(f"  Start (IST): 7 Feb 2026, 9:00 AM (dataset release)")
        self.stdout.write(f"  End (IST):   7 Feb 2026, 7:00 PM")
