"""BE-076 : forme des noms pour la recherche (`pg_trgm`, colonne `name_key` et son déclencheur).

Distincte de `boutik_search_text` (search/0001), qui prépare des phrases et retire « de », « des »
et « ne » : un nom saisi à moitié (« de » pour « Delta ») ne serait plus trouvé. Ici, rien n'est
retiré : accents et casse effacés, tout ce qui n'est ni lettre ni chiffre sépare les mots.
`unaccent` n'est qu'« stable » : nommer son dictionnaire permet de déclarer la fonction immuable.

La forme comparée est gardée dans une colonne, car la recalculer à chaque ligne examinée coûte
trop cher. Colonne ajoutée sans réécrire la table (nulle, reprise par `shops/0012`) et tenue par un
déclencheur : aussi pour la version précédente de l'API, encore en service au déploiement.
"""

from django.contrib.postgres.operations import TrigramExtension
from django.db import migrations, models

WAIT = "SET LOCAL lock_timeout = '5s'"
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
-- Texte indexé, à partir de la forme comparée : les mots, précédés d'un blanc (début de mot),
-- puis le nom d'un seul tenant (« Multi-Services » se trouve aussi par « multiservices »).
CREATE FUNCTION boutik_name_search(text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE STRICT
    AS $$ SELECT ' ' || $1 || ' ' || replace($1, ' ', '') $$;
"""
DROP = """
DROP FUNCTION boutik_name_search(text);
DROP FUNCTION boutik_name_key(text);
"""
CREATE_TRIGGER = """
CREATE FUNCTION shops_shop_name_key() RETURNS trigger LANGUAGE plpgsql AS $$
    BEGIN
        NEW.name_key := public.boutik_name_key(NEW.name);
        RETURN NEW;
    END $$;
CREATE TRIGGER shop_name_key_tg BEFORE INSERT OR UPDATE OF name, name_key ON shops_shop
    FOR EACH ROW EXECUTE FUNCTION shops_shop_name_key();
"""
DROP_TRIGGER = """
DROP TRIGGER shop_name_key_tg ON shops_shop;
DROP FUNCTION shops_shop_name_key();
"""


class Migration(migrations.Migration):
    dependencies = [
        ("search", "0001_french_unaccent"),
        ("shops", "0010_shopphoto_relink"),
    ]

    operations = [
        migrations.RunSQL(WAIT, migrations.RunSQL.noop),
        TrigramExtension(),
        migrations.RunSQL(CREATE, DROP),
        migrations.AddField(
            model_name="shop",
            name="name_key",
            field=models.TextField(editable=False, null=True),
        ),
        migrations.RunSQL(CREATE_TRIGGER, DROP_TRIGGER),
        migrations.RunSQL(migrations.RunSQL.noop, WAIT),
    ]
