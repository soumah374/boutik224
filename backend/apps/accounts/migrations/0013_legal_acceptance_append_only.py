"""Ajout seul tenu par la base (BE-075, m1).

Un déclencheur refuse toute modification et tout effacement d'une ligne, quel que soit le chemin :
`save()` d'un identifiant existant, `_base_manager`, `bulk_create(update_conflicts=True)`, SQL
direct. Il ne couvre pas `TRUNCATE` (utilisé par Django pour vider les bases de test) ni un rôle
qui désactive le déclencheur : une purge, le jour où une durée de conservation sera fixée, se fera
par une migration. Retour arrière : le déclencheur et sa fonction sont retirés, les lignes restent.
"""

from django.db import migrations

FORWARD = """
CREATE FUNCTION accounts_legalacceptance_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'accounts_legalacceptance est en ajout seul'
        USING ERRCODE = 'restrict_violation';
END
$$;
CREATE TRIGGER accounts_legalacceptance_append_only
    BEFORE UPDATE OR DELETE ON accounts_legalacceptance
    FOR EACH ROW EXECUTE FUNCTION accounts_legalacceptance_append_only();
"""

BACKWARD = """
DROP TRIGGER accounts_legalacceptance_append_only ON accounts_legalacceptance;
DROP FUNCTION accounts_legalacceptance_append_only();
"""


class Migration(migrations.Migration):
    dependencies = [("accounts", "0012_legal_acceptance")]

    operations = [migrations.RunSQL(FORWARD, BACKWARD)]
