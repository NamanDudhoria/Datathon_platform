"""
Delete all existing datathon data (submissions, progress, teams, etc.).
Usage:
  python manage.py delete_all_data
  python manage.py delete_all_data --keep-events  # Keep events and flags, delete only submissions/progress
  python manage.py delete_all_data --keep-users   # Keep user accounts, delete only datathon data
"""
from django.core.management.base import BaseCommand
from django.db import transaction


class Command(BaseCommand):
    help = "Delete all existing datathon data (submissions, progress, teams, notebooks, logs)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--keep-events",
            action="store_true",
            help="Keep events and flags, only delete submissions/progress/teams.",
        )
        parser.add_argument(
            "--keep-users",
            action="store_true",
            help="Keep user accounts, only delete datathon-related data.",
        )
        parser.add_argument(
            "--yes",
            action="store_true",
            help="Skip confirmation prompt.",
        )

    def handle(self, *args, **options):
        keep_events = options["keep_events"]
        keep_users = options["keep_users"]
        yes = options["yes"]

        if not yes:
            self.stdout.write(self.style.WARNING("This will DELETE all datathon data:"))
            if keep_events:
                self.stdout.write("  - Flag submissions and progress")
                self.stdout.write("  - Teams and memberships")
                self.stdout.write("  - Notebooks and presence")
                self.stdout.write("  - Monitoring and access logs")
            else:
                self.stdout.write("  - Events and flags")
                self.stdout.write("  - Flag submissions and progress")
                self.stdout.write("  - Teams and memberships")
                self.stdout.write("  - Notebooks and presence")
                self.stdout.write("  - Monitoring and access logs")
            if not keep_users:
                self.stdout.write("  - User accounts (except superusers)")
            self.stdout.write("")
            confirm = input("Type 'DELETE' to confirm: ")
            if confirm != "DELETE":
                self.stdout.write(self.style.ERROR("Cancelled."))
                return

        with transaction.atomic():
            # Flag data
            from flags.models import FlagSubmission, FlagProgress, Flag
            
            flag_submissions_count = FlagSubmission.objects.count()
            flag_progress_count = FlagProgress.objects.count()
            FlagSubmission.objects.all().delete()
            FlagProgress.objects.all().delete()
            self.stdout.write(
                self.style.SUCCESS(f"Deleted {flag_submissions_count} flag submissions and {flag_progress_count} flag progress records.")
            )

            if not keep_events:
                flags_count = Flag.objects.count()
                Flag.objects.all().delete()
                self.stdout.write(self.style.SUCCESS(f"Deleted {flags_count} flags."))

            # Teams and notebooks
            from events.models import Team, TeamMembership
            from notebooks.models import TeamNotebook, NotebookPresence, NotebookSession

            notebook_count = TeamNotebook.objects.count()
            presence_count = NotebookPresence.objects.count()
            session_count = NotebookSession.objects.count()
            TeamNotebook.objects.all().delete()
            NotebookPresence.objects.all().delete()
            NotebookSession.objects.all().delete()
            self.stdout.write(
                self.style.SUCCESS(f"Deleted {notebook_count} notebooks, {presence_count} presence records, {session_count} sessions.")
            )

            membership_count = TeamMembership.objects.count()
            team_count = Team.objects.count()
            TeamMembership.objects.all().delete()
            Team.objects.all().delete()
            self.stdout.write(
                self.style.SUCCESS(f"Deleted {team_count} teams and {membership_count} memberships.")
            )

            if not keep_events:
                from events.models import Event
                event_count = Event.objects.count()
                Event.objects.all().delete()
                self.stdout.write(self.style.SUCCESS(f"Deleted {event_count} events."))

            # Submissions and leaderboard
            from submissions.models import Submission, ExecutionTrace
            from leaderboard.models import LeaderboardEntry

            execution_trace_count = ExecutionTrace.objects.count()
            submission_count = Submission.objects.count()
            leaderboard_count = LeaderboardEntry.objects.count()

            ExecutionTrace.objects.all().delete()
            Submission.objects.all().delete()
            LeaderboardEntry.objects.all().delete()

            self.stdout.write(
                self.style.SUCCESS(
                    f"Deleted {submission_count} submissions, {execution_trace_count} execution traces, "
                    f"{leaderboard_count} leaderboard entries."
                )
            )

            # Monitoring and access logs
            from monitoring.models import FocusEvent, SuspiciousActivity
            from access_control.models import AccessLog, SessionLog

            focus_count = FocusEvent.objects.count()
            suspicious_count = SuspiciousActivity.objects.count()
            access_count = AccessLog.objects.count()
            session_log_count = SessionLog.objects.count()

            FocusEvent.objects.all().delete()
            SuspiciousActivity.objects.all().delete()
            AccessLog.objects.all().delete()
            SessionLog.objects.all().delete()

            self.stdout.write(
                self.style.SUCCESS(
                    f"Deleted {focus_count} focus events, {suspicious_count} suspicious activities, "
                    f"{access_count} access logs, {session_log_count} session logs."
                )
            )

            # Users (if not keeping)
            if not keep_users:
                from django.contrib.auth import get_user_model
                User = get_user_model()
                user_count = User.objects.filter(is_superuser=False).count()
                User.objects.filter(is_superuser=False).delete()
                self.stdout.write(self.style.SUCCESS(f"Deleted {user_count} user accounts (superusers kept)."))

        self.stdout.write(self.style.SUCCESS("\nAll data deleted successfully."))
