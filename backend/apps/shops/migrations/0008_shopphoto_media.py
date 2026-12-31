"""BE-077 : une photo de vitrine désigne un média.

Colonne nulle, sans valeur par défaut (ajout immédiat, sans réécriture de la table). L'ancienne API,
encore en service pendant le déploiement, insère sans elle. Les photos à clé libre gardent
`media_id` nul : conservées en base, elles ne sont plus publiées.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("shops", "0007_shop_daily_stat")]

    operations = [
        migrations.AddField(
            model_name="shopphoto",
            name="media_id",
            field=models.UUIDField(blank=True, null=True),
        ),
    ]
