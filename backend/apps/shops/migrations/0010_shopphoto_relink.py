"""BE-077 : après un retour arrière, relie à leur média les photos ajoutées entre-temps.

Le retour arrière supprime `media_id`, mais `storage_key` garde l'identifiant du média. Sans cette
reprise, réajouter le même média échouerait et le nettoyage le purgerait. Les clés libres d'avant
BE-077 (`shops/<id>/<fichier>`) n'ont pas cette forme : elles restent sans média. Sans effet à la
première application ; seuls des verrous de lignes sont pris.
"""

from django.db import migrations

RELINK = (
    "UPDATE shops_shopphoto SET media_id = storage_key::uuid "
    "WHERE media_id IS NULL "
    "AND storage_key ~ '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'"
)


class Migration(migrations.Migration):
    dependencies = [("shops", "0009_shopphoto_media_unique")]

    operations = [migrations.RunSQL(RELINK, migrations.RunSQL.noop)]
