from django.contrib.postgres.operations import UnaccentExtension
from django.db import migrations

# `unaccent` avant la racinisation : « électricien » et « electricien » donnent le même lexème.
# L'index garde les mots vides : sans son accent, « maïs », « né » ou « été » se confond avec l'un
# d'eux et disparaîtrait. Ils sont décidés à la requête, sur le mot tel que saisi (voir
# `apps.search.selectors`). Exception : « de », « des » et « ne », écrits sans accent, sont retirés
# du texte, sinon « dés » (réduit à « de » par la racinisation) et « né » les trouveraient.
# `to_tsvector('french_unaccent'::regconfig, ...)` est IMMUTABLE, donc indexable.
# Ponctuation ASCII (codes hexadécimaux, indépendants de la locale) remplacée par des espaces.
CREATE = r"""
CREATE FUNCTION boutik_search_text(text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
    AS $$ SELECT regexp_replace(
                     regexp_replace(normalize($1, NFC),
                                    '[\x21-\x2F\x3A-\x40\x5B-\x60\x7B-\x7E]+', ' ', 'g'),
                     '(^|\s)(de|des|ne)(?=\s|$)', ' ', 'gi') $$;
CREATE TEXT SEARCH DICTIONARY boutik_french_stem (TEMPLATE = snowball, LANGUAGE = french);
CREATE TEXT SEARCH CONFIGURATION french_unaccent (COPY = french);
ALTER TEXT SEARCH CONFIGURATION french_unaccent
    ALTER MAPPING FOR asciiword, asciihword, hword_asciipart WITH boutik_french_stem;
ALTER TEXT SEARCH CONFIGURATION french_unaccent
    ALTER MAPPING FOR hword, hword_part, word WITH unaccent, boutik_french_stem;
ALTER TEXT SEARCH CONFIGURATION french_unaccent
    ALTER MAPPING FOR numword, numhword, hword_numpart WITH unaccent, simple;
"""
DROP = """
DROP TEXT SEARCH CONFIGURATION french_unaccent;
DROP TEXT SEARCH DICTIONARY boutik_french_stem;
DROP FUNCTION boutik_search_text(text);
"""


class Migration(migrations.Migration):
    initial = True
    dependencies: list[tuple[str, str]] = []

    operations = [UnaccentExtension(), migrations.RunSQL(CREATE, DROP)]
