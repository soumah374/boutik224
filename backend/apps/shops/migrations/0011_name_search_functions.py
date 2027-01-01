"""BE-076 : forme des noms pour la recherche (`pg_trgm` et deux fonctions).

Distincte de `boutik_search_text` (search/0001), qui prépare des phrases et retire « de », « des »
et « ne » : un nom saisi à moitié (« de » pour « Delta ») ne serait plus trouvé. Ici, rien n'est
retiré : accents et casse effacés, tout ce qui n'est ni lettre ni chiffre sépare les mots.
`unaccent` n'est qu'« stable » : nommer son dictionnaire permet de déclarer la fonction immuable,
donc de l'indexer.
"""

from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations

# Dans l'ordre : signes combinants retirés après décomposition (accents, tons N'Ko, voyelles
# arabes), apostrophes « lettres » et caractères invisibles, sigles à points (« E.T.S. » -> « ets »),
# puis tout le reste sépare les mots.
CREATE = r"""
CREATE FUNCTION boutik_name_key(text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
    AS $$ SELECT btrim(regexp_replace(regexp_replace(
        lower(public.unaccent('public.unaccent'::regdictionary, normalize(regexp_replace(
            normalize($1, NFKD),
            '[\u0300-\u036f\u064b-\u065f\u0670\u07eb-\u07f3\u07fd\u200b-\u200f\ufeff]',
            '', 'g'), NFKC))),
        '(\m[[:alpha:]])\.(?=[[:alpha:]]\M)', '\1', 'g'),
        '([^[:alnum:]]|[\u02b9-\u02bc])+', ' ', 'g')) $$;
-- Texte indexé : les mots, précédés d'un blanc (début de mot), puis le nom d'un seul tenant
-- (« Multi-Services » se trouve aussi par « multiservices »).
CREATE FUNCTION boutik_name_search(text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
    AS $$ SELECT ' ' || k || ' ' || replace(k, ' ', '')
          FROM (SELECT public.boutik_name_key($1) AS k OFFSET 0) AS named $$;
"""
DROP = """
DROP FUNCTION boutik_name_search(text);
DROP FUNCTION boutik_name_key(text);
"""


class Migration(migrations.Migration):
    dependencies = [
        ("search", "0001_french_unaccent"),
        ("shops", "0010_shopphoto_relink"),
    ]

    operations = [TrigramExtension(), migrations.RunSQL(CREATE, DROP)]
