"""BE-077 : une photo de vitrine désigne un média.

Colonne nulle, sans valeur par défaut (ajout immédiat, sans réécriture de la table). L'ancienne API,
encore en service pendant le déploiement, insère sans elle. Les photos à clé libre gardent
`media_id` nul : conservées en base, elles ne sont plus publiées.
"""

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("shops", "0007_shop_daily_stat")]

    operations = [
        # L'ajout est immédiat mais exclusif : mieux vaut échouer et rejouer qu'attendre le verrou
        # derrière une requête longue, toutes les suivantes en file. La seconde garde sert au
        # retour arrière, qui déroule les opérations à l'envers.
        migrations.RunSQL("SET LOCAL lock_timeout = '5s'", migrations.RunSQL.noop),
        migrations.AddField(
            model_name="shopphoto",
            name="media_id",
            field=models.UUIDField(blank=True, null=True),
        ),
        migrations.RunSQL(migrations.RunSQL.noop, "SET LOCAL lock_timeout = '5s'"),
    ]
