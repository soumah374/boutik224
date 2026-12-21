"""QR code et lien court (BE-023) : code court unique, version et date de rotation du jeton.

Trois étapes pour les vitrines existantes : colonne nullable, remplissage d'un code court distinct
par vitrine, puis contrainte d'unicité et NOT NULL. Retour arrière : les colonnes sont supprimées
(aucune autre donnée n'est touchée).
"""

import secrets

from django.db import migrations, models

import apps.shops.qr

ALPHABET = apps.shops.qr.SHORT_CODE_ALPHABET
LENGTH = apps.shops.qr.SHORT_CODE_LENGTH


def fill_short_codes(apps_registry, schema_editor):
    shop_model = apps_registry.get_model("shops", "Shop")
    used = set()
    for shop in shop_model.objects.filter(short_code__isnull=True).iterator():
        code = "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))
        while code in used:
            code = "".join(secrets.choice(ALPHABET) for _ in range(LENGTH))
        used.add(code)
        shop_model.objects.filter(pk=shop.pk).update(short_code=code)


class Migration(migrations.Migration):
    dependencies = [
        ("shops", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="shop",
            name="qr_version",
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.AddField(
            model_name="shop",
            name="qr_rotated_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="shop",
            name="short_code",
            field=models.CharField(editable=False, max_length=8, null=True),
        ),
        migrations.RunPython(fill_short_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="shop",
            name="short_code",
            field=models.CharField(
                default=apps.shops.qr.unique_short_code,
                editable=False,
                max_length=8,
                unique=True,
            ),
        ),
    ]
