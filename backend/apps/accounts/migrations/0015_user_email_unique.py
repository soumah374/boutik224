"""Unicité de l'adresse, sans bloquer les écritures : index créé en concurrence."""

from django.db import migrations, models

INDEX = "uniq_user_email_hash"
# Hors transaction, `SET LOCAL` n'aurait aucun effet : réglage de session, remis à la fin.
SET_TIMEOUT = "SET lock_timeout = '5s'"
RESET_TIMEOUT = "RESET lock_timeout"


class Migration(migrations.Migration):
    atomic = False  # CREATE INDEX CONCURRENTLY est interdit dans une transaction

    dependencies = [("accounts", "0014_user_email")]

    operations = [
        migrations.RunSQL(SET_TIMEOUT, RESET_TIMEOUT),
        migrations.SeparateDatabaseAndState(
            database_operations=[
                # Un index laissé invalide par un essai interrompu est d'abord retiré.
                migrations.RunSQL(
                    sql=f"DROP INDEX CONCURRENTLY IF EXISTS {INDEX}",
                    reverse_sql=migrations.RunSQL.noop,
                ),
                migrations.RunSQL(
                    sql=(
                        f"CREATE UNIQUE INDEX CONCURRENTLY {INDEX} ON accounts_user (email_hash) "
                        "WHERE email_hash IS NOT NULL"
                    ),
                    reverse_sql=f"DROP INDEX CONCURRENTLY IF EXISTS {INDEX}",
                ),
            ],
            state_operations=[
                migrations.AddConstraint(
                    model_name="user",
                    constraint=models.UniqueConstraint(
                        condition=models.Q(("email_hash__isnull", False)),
                        fields=("email_hash",),
                        name=INDEX,
                    ),
                )
            ],
        ),
        migrations.RunSQL(RESET_TIMEOUT, SET_TIMEOUT),
    ]
