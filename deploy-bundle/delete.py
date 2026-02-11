# Open Django shell: python manage.py shell
# Then run these commands:

from django.db import transaction
from flags.models import FlagSubmission, FlagProgress, Flag
from events.models import Event, Team, TeamMembership
from notebooks.models import TeamNotebook, NotebookPresence, NotebookSession
from submissions.models import Submission, ExecutionTrace
from leaderboard.models import LeaderboardEntry
from monitoring.models import FocusEvent, SuspiciousActivity
from access_control.models import AccessLog, SessionLog
from django.contrib.auth import get_user_model

User = get_user_model()

# Delete in transaction
with transaction.atomic():
    # Flag data
    FlagSubmission.objects.all().delete()
    FlagProgress.objects.all().delete()
    Flag.objects.all().delete()
    
    # Notebooks
    TeamNotebook.objects.all().delete()
    NotebookPresence.objects.all().delete()
    NotebookSession.objects.all().delete()
    
    # Teams
    TeamMembership.objects.all().delete()
    Team.objects.all().delete()
    
    # Events
    Event.objects.all().delete()
    
    # Submissions
    ExecutionTrace.objects.all().delete()
    Submission.objects.all().delete()
    LeaderboardEntry.objects.all().delete()
    
    # Logs
    FocusEvent.objects.all().delete()
    SuspiciousActivity.objects.all().delete()
    AccessLog.objects.all().delete()
    SessionLog.objects.all().delete()
    
    # Users (except superusers)
    User.objects.filter(is_superuser=False).delete()

print("All data deleted!")