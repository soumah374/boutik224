"""Étape 3/3 : téléphone obligatoire, suppression de username."""

import apps.accounts.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0003_migrate_username_to_phone")]

    operations = [
        migrations.AlterField(
            model_name="user",
            name="phone",
            field=apps.accounts.fields.EncryptedPhoneField(verbose_name="téléphone"),
        ),
        migrations.AlterField(
            model_name="user",
            name="phone_hash",
            field=models.CharField(editable=False, max_length=64, unique=True),
        ),
        migrations.RemoveField(model_name="user", name="username"),
    ]
