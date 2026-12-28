from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations

# `unaccent` avant la racinisation : « électricien » et « electricien » donnent le même lexème.
# `to_tsvector('french_unaccent'::regconfig, ...)` est IMMUTABLE, donc indexable.
CREATE = """
CREATE TEXT SEARCH CONFIGURATION french_unaccent (COPY = french);
ALTER TEXT SEARCH CONFIGURATION french_unaccent
    ALTER MAPPING FOR hword, hword_part, word WITH unaccent, french_stem;
"""
DROP = "DROP TEXT SEARCH CONFIGURATION french_unaccent;"


class Migration(migrations.Migration):
    initial = True
    dependencies: list[tuple[str, str]] = []

    operations = [UnaccentExtension(), migrations.RunSQL(CREATE, DROP)]
