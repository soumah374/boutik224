"""BE-076 : index de la recherche par nom, sur les seules vitrines actives.

Créé en mode concurrent (hors transaction) : les écritures ne sont pas bloquées. `lock_timeout` :
si une longue transaction retient la table, la migration échoue au lieu d'attendre. La suppression
préalable la rend rejouable après une création interrompue, qui laisse un index invalide.
"""

import django.contrib.postgres.indexes
from django.db import migrations, models

import apps.core.search_text

INDEX = "shop_name_trgm_idx"
WAIT = "SET lock_timeout = '5s'"
DONE = "RESET lock_timeout"
DROP = f"DROP INDEX CONCURRENTLY IF EXISTS {INDEX}"
CREATE = (
    f"CREATE INDEX CONCURRENTLY {INDEX} ON shops_shop "
    "USING gin (boutik_name_search(name_key) gin_trgm_ops) WHERE status = 'active'"
)


class Migration(migrations.Migration):
    atomic = False

    dependencies = [("shops", "0012_name_search_backfill")]

    operations = [
        migrations.SeparateDatabaseAndState(
            database_operations=[
                migrations.RunSQL(
                    sql=[WAIT, DROP, CREATE, DONE], reverse_sql=[WAIT, DROP, DONE]
                ),
            ],
            state_operations=[
                migrations.AddIndex(
                    model_name="shop",
                    index=django.contrib.postgres.indexes.GinIndex(
                        django.contrib.postgres.indexes.OpClass(
                            apps.core.search_text.NameSearch("name_key"), name="gin_trgm_ops"
                        ),
                        condition=models.Q(("status", "active")),
                        name=INDEX,
                    ),
                ),
            ],
        ),
    ]
