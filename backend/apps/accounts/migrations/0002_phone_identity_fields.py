"""Étape 1/3 : ajoute les champs d'identité par téléphone (nullable) sans rien retirer."""

import apps.accounts.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="phone",
            field=apps.accounts.fields.EncryptedPhoneField(null=True, verbose_name="téléphone"),
        ),
        migrations.AddField(
            model_name="user",
            name="phone_hash",
            field=models.CharField(editable=False, max_length=64, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="user",
            name="phone_verified_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="user",
            name="role",
            field=models.CharField(
                choices=[
                    ("client", "Client"),
                    ("pro", "Professionnel"),
                    ("ambassador", "Ambassadeur"),
                    ("moderator", "Modérateur"),
                    ("admin", "Administrateur"),
                ],
                default="client",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="user",
            name="language",
            field=models.CharField(
                choices=[("fr", "Français")], default="fr", max_length=5
            ),
        ),
        migrations.AlterField(
            model_name="user",
            name="username",
            field=models.CharField(max_length=150, null=True, unique=True),
        ),
    ]
