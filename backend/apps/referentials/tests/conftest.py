import pytest
from django.apps import apps
from django.core.cache import cache
from django.core.management import call_command, get_commands


@pytest.fixture(autouse=True)
def _clean_cache():
    cache.clear()
    yield
    cache.clear()


def referentials_installed() -> bool:
    return apps.is_installed("apps.referentials")


@pytest.fixture
def loaded(db):
    """Charge les référentiels via la commande officielle."""
    assert "load_referentials" in get_commands(), "commande load_referentials absente"
    call_command("load_referentials")
