import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture(autouse=True)
def _isolated_redis_and_sms():
    """Chaque test repart d'un Redis vide et d'une boîte d'envoi SMS vide."""
    from apps.core.sms_providers import InMemorySmsSender
    from apps.core.tests import fake_redis

    fake_redis.reset()
    InMemorySmsSender.clear()
    yield
    fake_redis.reset()
    InMemorySmsSender.clear()


@pytest.fixture
def sms_outbox():
    """Messages « envoyés » par le faux fournisseur pendant le test."""
    from apps.core.sms_providers import InMemorySmsSender

    return InMemorySmsSender.sent


@pytest.fixture(autouse=True)
def _production_sms_sender_env(monkeypatch):
    """Les tests qui importent config.settings.prod doivent trouver un SMS_SENDER explicite.

    Valeur factice (jamais instanciée : seuls les réglages sont lus).
    """
    monkeypatch.setenv("SMS_SENDER", "apps.core.sms_providers.ExampleProductionSender")
