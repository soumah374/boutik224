"""Validation de la contrainte : un verrou qui laisse lire et écrire."""

from django.contrib.postgres.operations import ValidateConstraint
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("accounts", "0016_user_email_complete")]

    operations = [ValidateConstraint(model_name="user", name="user_email_complete")]
