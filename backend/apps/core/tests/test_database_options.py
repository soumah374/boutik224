"""BE-030, contre-revue : JIT de PostgreSQL coupé pour les connexions de l'application."""

import pytest
from django.db import connection


def connection_options(url_options: dict, *, connect_timeout: int) -> dict:
    from config.settings.database import connection_options as build

    return build(url_options, connect_timeout=connect_timeout)


@pytest.mark.django_db
def test_application_connections_run_without_jit():
    with connection.cursor() as cursor:
        cursor.execute("SHOW jit")
        assert cursor.fetchone()[0] == "off"


def test_options_of_the_database_url_are_kept():
    options = connection_options(
        {"sslmode": "require", "options": "-c search_path=boutik"}, connect_timeout=5
    )

    assert options == {
        "sslmode": "require",
        "options": "-c jit=off -c search_path=boutik",
        "connect_timeout": 5,
    }


def test_the_url_may_turn_jit_back_on():
    """La dernière valeur l'emporte : un réglage explicite de l'exploitant reste maître."""
    options = connection_options({"options": "-c jit=on"}, connect_timeout=5)

    assert options["options"] == "-c jit=off -c jit=on"


def test_without_url_options():
    assert connection_options({}, connect_timeout=3) == {
        "options": "-c jit=off",
        "connect_timeout": 3,
    }
