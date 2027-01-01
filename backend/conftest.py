import pytest
from rest_framework.test import APIClient

from apps.core.tests.prod_env import PROD_SECRETS

# `pytester` : tests du greffon ; `ci.shards` : inactif sans BOUTIK_TEST_SHARD (BE-078).
pytest_plugins = ["pytester", "ci.shards"]


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture(autouse=True)
def _no_external_network(monkeypatch):
    """Aucune sortie réseau vers l'extérieur (voir apps/core/tests/network_guard.py)."""
    from apps.core.tests import network_guard

    network_guard.install(monkeypatch)


@pytest.fixture(autouse=True)
def _isolated_redis_and_sms():
    """Chaque test repart d'un Redis vide et d'une boîte d'envoi SMS vide."""
    from apps.core.sms_providers import InMemorySmsSender
    from apps.core.tests import fake_redis

    fake_redis.reset()
    InMemorySmsSender.clear()
    _clear_email_outbox()
    yield
    fake_redis.reset()
    InMemorySmsSender.clear()
    _clear_email_outbox()


def _clear_email_outbox() -> None:
    from apps.core.mailer import InMemoryEmailSender

    InMemoryEmailSender.clear()


@pytest.fixture
def email_outbox():
    """E-mails « envoyés » par le faux fournisseur pendant le test (BE-014-a)."""
    from apps.core.mailer import InMemoryEmailSender

    return InMemoryEmailSender.sent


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


@pytest.fixture(autouse=True)
def _production_s3_env(monkeypatch):
    """Les tests qui importent config.settings.prod doivent trouver une configuration S3 complète.

    Valeurs factices (aucun appel : seuls les réglages sont lus).
    """
    # Le compose de dev injecte les points d'accès MinIO (http) : ils ne doivent pas fuiter ici.
    for name in ("S3_ENDPOINT_URL", "S3_PUBLIC_ENDPOINT_URL", "S3_ADDRESSING_STYLE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("S3_BUCKET", "boutik224-media")
    monkeypatch.setenv("S3_REGION", "eu-west-3")
    monkeypatch.setenv("S3_ACCESS_KEY_ID", "AKIAEXAMPLEPROD")
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "prod-secret-not-a-real-secret")
    monkeypatch.setenv("MEDIA_PUBLIC_BASE_URL", "https://media.boutik224.example")


@pytest.fixture(autouse=True)
def _restore_event_handlers():
    """Des tests vident le registre des consommateurs d'événements (`clear_handlers`) : sans
    restauration, les tests suivants livrent des événements que plus personne ne consomme."""
    from apps.core import events

    saved = {name: list(handlers) for name, handlers in events._handlers.items()}
    yield
    events.clear_handlers()
    events._handlers.update(saved)
