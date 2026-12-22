import pytest
from rest_framework.test import APIClient

from apps.core.tests.prod_env import PROD_SECRETS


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
def sms_outbox(db):
    """Messages « envoyés » par le faux fournisseur pendant le test.

    Dépend de `db` : tout envoi de SMS écrit un `SmsLog` (BE-014).
    """
    from apps.core.sms_providers import InMemorySmsSender

    return InMemorySmsSender.sent


@pytest.fixture(autouse=True)
def _production_sms_providers_env(monkeypatch):
    """Les tests qui importent config.settings.prod doivent trouver des fournisseurs SMS réels.

    Valeurs factices (aucun appel : seuls les réglages sont lus).
    """
    monkeypatch.setenv("SMS_PROVIDERS", "aggregator")
    monkeypatch.setenv("SMS_AGGREGATOR_BASE_URL", "https://agg.example.test/api")
    monkeypatch.setenv("SMS_AGGREGATOR_API_KEY", "agg-prod-key-not-a-real-secret")
    monkeypatch.setenv("SMS_AGGREGATOR_SENDER_ID", "Boutik224")
    # Clés et proxy valides (BE-001-a) : l'environnement de test porte des clés de test, que
    # prod.py refuse. Valeurs factices, générées pour les tests.
    for name, value in PROD_SECRETS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("TRUSTED_PROXY_COUNT", "1")


@pytest.fixture
def sms_http(settings):
    """Deux fournisseurs HTTP (agrégateur puis opérateur) avec des valeurs de TEST factices."""
    from apps.core.tests import sms_helpers as h

    settings.SMS_PROVIDERS = ["aggregator", "operator"]
    settings.SMS_AGGREGATOR_BASE_URL = h.AGG_BASE
    settings.SMS_AGGREGATOR_API_KEY = h.AGG_KEY
    settings.SMS_AGGREGATOR_SENDER_ID = h.SENDER
    settings.SMS_OPERATOR_BASE_URL = h.OP_BASE
    settings.SMS_OPERATOR_API_KEY = h.OP_KEY
    settings.SMS_OPERATOR_SENDER_ID = h.SENDER
    settings.SMS_AGGREGATOR_CONNECT_TIMEOUT = 1.5
    settings.SMS_AGGREGATOR_READ_TIMEOUT = 2.5
    settings.SMS_OPERATOR_CONNECT_TIMEOUT = 1.0
    settings.SMS_OPERATOR_READ_TIMEOUT = 3.0
    settings.SMS_CIRCUIT_THRESHOLD = 0  # coupe-circuit testé à part
    return settings
