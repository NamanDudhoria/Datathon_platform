# Add code to Flag, FlagSubmission model

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def set_flag_codes(apps, schema_editor):
    Flag = apps.get_model("flags", "Flag")
    codes = [
        "problem_statement", "data_cleaning", "baseline_signal", "transactional_gain",
        "behavioral_heterogeneity", "temporal_awareness", "segment_sensitivity", "robustness", "key_insight",
    ]
    for i, flag in enumerate(Flag.objects.order_by("id")):
        flag.code = codes[i] if i < len(codes) else f"flag_{flag.id}"
        flag.save()


class Migration(migrations.Migration):

    dependencies = [
        ("events", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("flags", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="flag",
            name="code",
            field=models.CharField(blank=True, default="custom", help_text="e.g. problem_statement, data_cleaning", max_length=64),
        ),
        migrations.RunPython(set_flag_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="flag",
            name="code",
            field=models.CharField(help_text="e.g. problem_statement, data_cleaning", max_length=64),
        ),
        migrations.AddConstraint(
            model_name="flag",
            constraint=models.UniqueConstraint(fields=("event", "code"), name="flags_flag_unique_event_code"),
        ),
        migrations.AlterField(
            model_name="flag",
            name="dataset",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="flags", to="datasets.dataset"),
        ),
        migrations.CreateModel(
            name="FlagSubmission",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("payload", models.JSONField(blank=True, default=dict)),
                ("status", models.CharField(choices=[("pending", "Pending"), ("passed", "Passed"), ("failed", "Failed")], default="pending", max_length=16)),
                ("score", models.FloatField(blank=True, null=True)),
                ("feedback", models.TextField(blank=True)),
                ("evaluated_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("flag", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="submissions", to="flags.flag")),
                ("team", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, to="events.team")),
                ("user", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
            ],
            options={
                "ordering": ["-created_at"],
            },
        ),
        migrations.AddConstraint(
            model_name="flagprogress",
            constraint=models.UniqueConstraint(fields=("flag", "participant"), name="flags_flagprogress_unique_flag_participant"),
        ),
    ]
