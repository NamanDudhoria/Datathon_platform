"""
Single Datathon: 7 Feb 2026, 9:00 AM IST (dataset release) to 7:00 PM IST (end).
No organiser; this is the only event. All times in IST.
"""
from datetime import datetime

from django.utils import timezone

IST = timezone.get_fixed_timezone(330)  # UTC+5:30

# 7 February 2026: datasets release 9:00 AM IST, event ends 7:00 PM IST
DATATHON_RELEASE_IST = datetime(2026, 2, 7, 9, 0, 0)
DATATHON_END_IST = datetime(2026, 2, 7, 19, 0, 0)


def get_release_utc():
    """Dataset release time (9:00 AM IST 7 Feb 2026) as timezone-aware UTC."""
    return timezone.make_aware(DATATHON_RELEASE_IST, IST)


def get_end_utc():
    """Datathon end time (7:00 PM IST 7 Feb 2026) as timezone-aware UTC."""
    return timezone.make_aware(DATATHON_END_IST, IST)


def datasets_released():
    """True if current time (UTC) is at or after 9:00 AM IST on 7 Feb 2026."""
    return timezone.now() >= get_release_utc()


def datathon_ended():
    """True if current time (UTC) is after 7:00 PM IST on 7 Feb 2026."""
    return timezone.now() > get_end_utc()


def datathon_live():
    """True if we are within the window 9:00 AM–7:00 PM IST on 7 Feb 2026."""
    return datasets_released() and not datathon_ended()
