"""
Generate 7 PM IST backup ZIP for each team: both datasets + team notebook.
Schedule via cron at 7:00 PM IST, e.g.:
  0 19 * * * TZ=Asia/Kolkata python /app/manage.py generate_7pm_zips
Or run manually to generate for "today" in IST.
"""
import os
import zipfile
from io import BytesIO

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from events.models import Team
from notebooks.models import TeamNotebook
from notebooks.signals import EMPTY_NOTEBOOK, ensure_team_notebook_file

IST = timezone.get_fixed_timezone(330)  # UTC+5:30 = 330 minutes
DATASET_FILES = ["train.csv", "transactions_datathon_ready.csv"]


class Command(BaseCommand):
    help = "Generate 7 PM IST backup ZIP per team (datasets + notebook). Run at 7:00 PM IST."

    def handle(self, *args, **options):
        dataset_dir = settings.DATASET_DIR
        media_root = settings.MEDIA_ROOT
        now_ist = timezone.now().astimezone(IST)
        date_str = now_ist.strftime("%Y-%m-%d")
        out_dir = os.path.join(media_root, "team_zips", date_str)
        os.makedirs(out_dir, exist_ok=True)

        teams = Team.objects.filter(event__is_active=True).prefetch_related("notebook")
        count = 0
        for team in teams:
            buf = BytesIO()
            with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
                for fname in DATASET_FILES:
                    path = os.path.join(dataset_dir, fname)
                    if os.path.isfile(path):
                        zf.write(path, fname)
                try:
                    tn = team.notebook
                except TeamNotebook.DoesNotExist:
                    tn = TeamNotebook.objects.create(
                        team=team,
                        content=dict(EMPTY_NOTEBOOK),
                    )
                    ensure_team_notebook_file(tn)
                path = os.path.join(media_root, tn.file_path) if tn.file_path else None
                if path and os.path.isfile(path):
                    zf.write(path, f"team_{team.id}.ipynb")
                else:
                    ensure_team_notebook_file(tn)
                    path = os.path.join(media_root, tn.file_path)
                    if os.path.isfile(path):
                        zf.write(path, f"team_{team.id}.ipynb")

            out_path = os.path.join(out_dir, f"team_{team.id}.zip")
            with open(out_path, "wb") as f:
                f.write(buf.getvalue())
            count += 1
            self.stdout.write(f"Wrote {out_path}")
        self.stdout.write(self.style.SUCCESS(f"Generated {count} team ZIP(s)."))
