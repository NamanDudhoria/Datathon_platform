# Generated manually for TeamNotebook

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("events", "0001_initial"),
        ("notebooks", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="TeamNotebook",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("file_path", models.CharField(blank=True, max_length=512)),
                ("content", models.JSONField(blank=True, default=dict)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("team", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="notebook", to="events.team")),
            ],
        ),
    ]
