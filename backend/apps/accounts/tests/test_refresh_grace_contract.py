"""BE-013-b : migration compatible avec l'ancien code et contrat OpenAPI."""

import uuid
from pathlib import Path

import pytest
import yaml
from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from drf_spectacular.generators import SchemaGenerator

from apps.accounts.models import Device

from .factories import UserFactory

BEFORE = [("accounts", "0008_admin_otp_refused_busy")]
AFTER = [("accounts", "0010_device_last_seen_published")]


def _insert_like_the_previous_release(user_pk: int, device_id: uuid.UUID) -> None:
    """INSERT sans les nouvelles colonnes, comme le ferait le code encore en service."""
    with connection.cursor() as cursor:
        cursor.execute(
            "INSERT INTO accounts_device "
            "(user_id, device_id, name, refresh_jti, created_at, last_seen_at, revoked_at) "
            "VALUES (%s, %s, '', %s, now(), now(), NULL)",
            [user_pk, device_id, "b" * 32],
        )


@pytest.mark.django_db
def test_the_previous_release_can_still_create_devices():
    device_id = uuid.uuid4()
    _insert_like_the_previous_release(UserFactory().pk, device_id)
    device = Device.objects.get(device_id=device_id)
    assert device.previous_refresh_jti == ""
    assert device.rotated_refresh_jti == ""
    assert device.refresh_rotated_at is None
    assert device.last_seen_published_at is None


@pytest.mark.django_db(transaction=True)
def test_migration_is_reversible_and_keeps_existing_devices():
    device_id = uuid.uuid4()
    user_pk = UserFactory().pk
    try:
        MigrationExecutor(connection).migrate(BEFORE)
        _insert_like_the_previous_release(user_pk, device_id)
        MigrationExecutor(connection).migrate(AFTER)
        device = Device.objects.get(device_id=device_id)
        assert device.refresh_jti == "b" * 32
        assert device.last_seen_published_at is None
    finally:
        executor = MigrationExecutor(connection)
        executor.migrate(executor.loader.graph.leaf_nodes())


def test_contract_documents_the_grace_delay():
    schema = SchemaGenerator().get_schema(request=None, public=True)
    description = schema["paths"]["/api/v1/auth/refresh/"]["post"]["description"]
    assert "délai de grâce" in description
    assert "60 s" in description
    assert "0 à 60" in description


def test_development_compose_forwards_the_setting():
    compose = yaml.safe_load((Path(settings.BASE_DIR) / "compose.yaml").read_text())
    for service in ("api", "worker", "beat"):
        environment = compose["services"][service]["environment"]
        assert environment["REFRESH_REUSE_GRACE_SECONDS"] == "${REFRESH_REUSE_GRACE_SECONDS:-60}"
