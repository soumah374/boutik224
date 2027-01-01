"""Migrations de l'adresse e-mail (BE-014-a) : jamais d'attente sans fin derrière un verrou."""

import pytest
from django.core.management import call_command

pytestmark = pytest.mark.django_db

TABLES = {
    "0014": "ALTER TABLE",
    "0015": "CONCURRENTLY",
    "0016": "ALTER TABLE",
    "0017": "ALTER TABLE",
}


@pytest.mark.parametrize("backwards", [False, True], ids=["aller", "retour"])
@pytest.mark.parametrize("name", TABLES)
def test_no_migration_waits_forever_for_a_lock(capsys, name, backwards):
    call_command("sqlmigrate", "accounts", name, backwards=backwards)
    sql = capsys.readouterr().out
    if name == "0017" and backwards:
        return  # défaire une validation n'exécute aucune requête
    # 0015 n'est pas transactionnelle : `SET LOCAL` n'y aurait aucun effet.
    guard = "SET lock_timeout" if name == "0015" else "SET LOCAL lock_timeout"
    assert guard in sql
    assert sql.index(guard) < sql.index(TABLES[name])
    if name == "0015":
        assert sql.rindex("RESET lock_timeout") > sql.rindex("CONCURRENTLY")
