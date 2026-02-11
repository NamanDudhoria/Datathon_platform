from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="platformsettings",
            name="warning_tab_switches",
            field=models.PositiveIntegerField(blank=True, null=True),
        ),
    ]
