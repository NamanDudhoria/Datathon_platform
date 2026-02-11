import json
import os

from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from events.models import Team

from .models import TeamNotebook

# Starter cell: load competition datasets. In Colab, upload CSVs to /content/ or set PLATFORM_URL.
DATASET_IMPORT_CELL_SOURCE = '''# --- Load competition datasets ---
# In Colab: upload train.csv and transactions_datathon_ready.csv (from the datathon site) to the file browser (left pane), or set PLATFORM_URL below to fetch from the API.

import pandas as pd
import os
import io

DATASET_DIR = os.environ.get("DATASET_DIR", "")

if DATASET_DIR:
    # Server/platform: load from DATASET_DIR
    train = pd.read_csv(os.path.join(DATASET_DIR, "train.csv"))
    transactions = pd.read_csv(os.path.join(DATASET_DIR, "transactions_datathon_ready.csv"))
else:
    # Colab / local: try /content/ first (Colab uploads), then API if PLATFORM_URL is set
    content_train = "/content/train.csv"
    content_trans = "/content/transactions_datathon_ready.csv"
    if os.path.isfile(content_train) and os.path.isfile(content_trans):
        train = pd.read_csv(content_train)
        transactions = pd.read_csv(content_trans)
    else:
        import requests
        BASE = os.environ.get("PLATFORM_URL", "").rstrip("/")
        if not BASE:
            raise FileNotFoundError(
                "Datasets not found. In Colab: upload train.csv and transactions_datathon_ready.csv "
                "to the file browser (left pane), then re-run. Or set PLATFORM_URL to your datathon site."
            )
        r1 = requests.get(f"{BASE}/api/datasets/train.csv/", headers={"Accept": "text/csv"})
        r2 = requests.get(f"{BASE}/api/datasets/transactions_datathon_ready.csv/", headers={"Accept": "text/csv"})
        if r1.status_code != 200 or r2.status_code != 200:
            raise Exception("Could not load from API. Upload the CSV files to Colab (left pane) instead.")
        train = pd.read_csv(io.BytesIO(r1.content))
        transactions = pd.read_csv(io.BytesIO(r2.content))

print("train:", train.shape, "| transactions:", transactions.shape)
'''

EMPTY_NOTEBOOK = {
    "cells": [
        {
            "cell_type": "code",
            "execution_count": None,
            "metadata": {},
            "outputs": [],
            "source": [line + "\n" for line in DATASET_IMPORT_CELL_SOURCE.strip().split("\n")],
        },
    ],
    "metadata": {"kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"}},
    "nbformat": 4,
    "nbformat_minor": 4,
}


def ensure_team_notebook_file(team_notebook):
    """Create or update the .ipynb file on disk from team_notebook.content."""
    if not team_notebook.team_id:
        return
    subdir = os.path.join(settings.MEDIA_ROOT, "team_notebooks")
    os.makedirs(subdir, exist_ok=True)
    filename = f"team_{team_notebook.team_id}.ipynb"
    rel_path = os.path.join("team_notebooks", filename)
    path = os.path.join(settings.MEDIA_ROOT, rel_path)
    content = team_notebook.content if team_notebook.content else EMPTY_NOTEBOOK
    with open(path, "w", encoding="utf-8") as f:
        json.dump(content, f, indent=1)
    if team_notebook.file_path != rel_path:
        team_notebook.file_path = rel_path
        team_notebook.save(update_fields=["file_path"])


@receiver(post_save, sender=Team)
def create_team_notebook(sender, instance, created, **kwargs):
    if created:
        tn = TeamNotebook.objects.create(
            team=instance,
            content=EMPTY_NOTEBOOK.copy(),
        )
        ensure_team_notebook_file(tn)