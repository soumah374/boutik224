from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0009_device_refresh_grace")]

    operations = [
        migrations.AddField(
            model_name="device",
            name="last_seen_published_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
