# Ensure flags_flag has a 'code' column (fixes DB that was missing 0002 schema change)

from django.db import migrations, connection

CODES = [
    "problem_statement", "data_cleaning", "baseline_signal", "transactional_gain",
    "behavioral_heterogeneity", "temporal_awareness", "segment_sensitivity", "robustness", "key_insight",
]


def ensure_code_column(apps, schema_editor):
    """Add code column to flags_flag if missing; backfill existing rows."""
    with connection.cursor() as cursor:
        if connection.vendor == "postgresql":
            cursor.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'flags_flag'"
            )
            columns = [row[0] for row in cursor.fetchall()]
        else:
            cursor.execute("PRAGMA table_info(flags_flag)")
            columns = [row[1] for row in cursor.fetchall()]
    if "code" in columns:
        return
    with connection.cursor() as cursor:
        cursor.execute(
            "ALTER TABLE flags_flag ADD COLUMN code VARCHAR(64) NOT NULL DEFAULT 'custom'"
        )
    # Backfill codes for existing flags by id order
    Flag = apps.get_model("flags", "Flag")
    for i, flag in enumerate(Flag.objects.order_by("id")):
        flag.code = CODES[i] if i < len(CODES) else f"flag_{flag.id}"
        flag.save(update_fields=["code"])


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("flags", "0002_flag_code_and_flag_submission"),
    ]

    operations = [
        migrations.RunPython(ensure_code_column, noop),
    ]
