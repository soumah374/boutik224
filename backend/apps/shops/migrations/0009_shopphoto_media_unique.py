"""BE-077 : un média n'est qu'une fois photo de vitrine.

Index unique créé en mode concurrent (hors transaction) : les écritures ne sont pas bloquées. La
suppression préalable rend la migration rejouable après une création interrompue, qui laisse un
index invalide.
"""

from django.db import migrations, models

INDEX = "uniq_photo_media"


class Migration(migrations.Migration):
    atomic = False

    dependencies = [("shops", "0008_shopphoto_media")]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql=[
                        f"DROP INDEX CONCURRENTLY IF EXISTS {INDEX}",
                        f"CREATE UNIQUE INDEX CONCURRENTLY {INDEX} "
                        "ON shops_shopphoto (media_id) WHERE media_id IS NOT NULL",
                    ],
                    reverse_sql=f"DROP INDEX CONCURRENTLY IF EXISTS {INDEX}",
                ),
            ],
            state_operations=[
                migrations.AddConstraint(
                    model_name="shopphoto",
                    constraint=models.UniqueConstraint(
                        condition=models.Q(("media_id__isnull", False)),
                        fields=("media_id",),
                        name=INDEX,
                    ),
                ),
            ],
        ),
    ]
