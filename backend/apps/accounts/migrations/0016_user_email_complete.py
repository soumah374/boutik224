"""Les trois colonnes de l'adresse vont ensemble. Ajoutée sans relire la table (NOT VALID)."""

from django.contrib.postgres.operations import AddConstraintNotValid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0015_user_email_unique")]

    operations = [
        migrations.RunSQL("SET LOCAL lock_timeout = '5s'", migrations.RunSQL.noop),
        AddConstraintNotValid(
            model_name="user",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("email__isnull", True),
                    ("email_hash__isnull", True),
                    ("email_verified_at__isnull", True),
                )
                | models.Q(
                    ("email__isnull", False),
                    ("email_hash__isnull", False),
                    ("email_verified_at__isnull", False),
                ),
                name="user_email_complete",
            ),
        ),
        migrations.RunSQL(migrations.RunSQL.noop, "SET LOCAL lock_timeout = '5s'"),
    ]
