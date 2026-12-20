"""Migration de données username -> téléphone chiffré (0003) et son retour arrière."""

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from apps.core.crypto import blind_index, decrypt

BEFORE = [("accounts", "0002_phone_identity_fields")]
DATA = [("accounts", "0003_migrate_username_to_phone")]
AFTER = [("accounts", "0004_finalize_phone_identity")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return executor.loader.project_state(targets).apps


@pytest.fixture
def at_before_state():
    apps = migrate(BEFORE)
    yield apps
    apps_final = migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())
    apps_final.get_model("accounts", "User").objects.all().delete()


@pytest.mark.django_db(transaction=True)
def test_usernames_that_are_phone_numbers_become_encrypted_phones(at_before_state):
    old = at_before_state.get_model("accounts", "User")
    old.objects.create(username="622 12 34 56", password="x")
    old.objects.create(username="+224 655 00 00 01", password="x")

    new = migrate(AFTER).get_model("accounts", "User")

    phones = {decrypt(row.phone) for row in new.objects.all()}
    assert phones == {"+224622123456", "+224655000001"}
    for row in new.objects.all():
        assert row.phone_hash == blind_index(decrypt(row.phone))
        assert "622123456" not in row.phone and "655000001" not in row.phone


@pytest.mark.django_db(transaction=True)
def test_migration_aborts_without_data_loss_when_a_username_is_not_a_phone(at_before_state):
    old = at_before_state.get_model("accounts", "User")
    old.objects.create(username="admin", password="x")
    old.objects.create(username="622 12 34 56", password="x")

    with pytest.raises(RuntimeError) as exc:
        migrate(DATA)

    assert "1 compte" in str(exc.value)
    assert "622" not in str(exc.value)
    assert old.objects.count() == 2


@pytest.mark.django_db(transaction=True)
def test_migration_aborts_when_two_usernames_collapse_to_the_same_phone(at_before_state):
    old = at_before_state.get_model("accounts", "User")
    old.objects.create(username="622 12 34 56", password="x")
    old.objects.create(username="+224622123456", password="x")

    with pytest.raises(RuntimeError, match="même numéro"):
        migrate(DATA)


@pytest.mark.django_db(transaction=True)
def test_reverse_migration_restores_usernames_from_encrypted_phones(at_before_state):
    old = at_before_state.get_model("accounts", "User")
    old.objects.create(username="622 12 34 56", password="x")
    migrate(AFTER)

    restored = migrate(BEFORE).get_model("accounts", "User")

    assert list(restored.objects.values_list("username", flat=True)) == ["+224622123456"]
