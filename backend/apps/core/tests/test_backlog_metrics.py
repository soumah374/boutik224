"""BE-021-e : arriérés exposés sur /metrics, et règles d'alerte livrées avec le code."""

import re
import threading
import uuid
from datetime import timedelta
from time import monotonic

import pytest
import yaml
from django.conf import settings as django_settings
from django.db import DatabaseError, OperationalError, connection, transaction
from django.utils import timezone

from apps.core import backlog_metrics
from apps.core.models import FailedEvent, OutboxEvent

pytestmark = pytest.mark.django_db

RULES = django_settings.BASE_DIR / "observability" / "alerts.yml"


def page(api_client) -> dict[str, float]:
    response = api_client.get("/metrics")
    assert response.status_code == 200
    lines = [line for line in response.content.decode().splitlines() if line.startswith("boutik_")]
    return {name: float(value) for name, value in (line.rsplit(" ", 1) for line in lines)}


def event(minutes_ago: int, published: bool = False) -> None:
    row = OutboxEvent.objects.create(event_type="x", payload={"secret": "valeur-privee"})
    now = timezone.now()
    OutboxEvent.objects.filter(pk=row.pk).update(
        created_at=now - timedelta(minutes=minutes_ago), published_at=now if published else None
    )


def failure(status: str) -> None:
    FailedEvent.objects.create(event_id=uuid.uuid4(), event_type="x", consumer="c", status=status)


def test_an_empty_backlog_is_exposed_as_zero(api_client):
    values = page(api_client)
    assert values["boutik_outbox_pending"] == 0
    assert values["boutik_outbox_oldest_pending_age_seconds"] == 0
    assert values["boutik_failed_events"] == 0
    assert values["boutik_backlog_up"] == 1


def test_pending_events_and_definitive_failures_are_counted(api_client):
    event(5)
    event(20)
    event(90, published=True)
    failure("failed")
    failure("retrying")
    failure("resolved")

    values = page(api_client)

    assert values["boutik_outbox_pending"] == 2
    assert values["boutik_outbox_oldest_pending_age_seconds"] == pytest.approx(1200, abs=30)
    assert values["boutik_failed_events"] == 1
    assert "valeur-privee" not in api_client.get("/metrics").content.decode()


def test_the_backlog_is_also_exposed_in_multiprocess_mode(api_client, tmp_path, monkeypatch):
    monkeypatch.setenv("PROMETHEUS_MULTIPROC_DIR", str(tmp_path))
    event(1)
    assert page(api_client)["boutik_outbox_pending"] == 1


def test_a_database_failure_keeps_the_page_and_is_visible(api_client, monkeypatch, caplog):
    def broken():
        raise DatabaseError("détail interne")

    monkeypatch.setitem(backlog_metrics._SOURCES, "broken", broken)

    values = page(api_client)

    assert values["boutik_backlog_up"] == 0
    assert values["boutik_outbox_pending"] == 0  # les autres restent exposées
    assert "backlog_metrics_failed" in caplog.text and "détail interne" not in caplog.text


@pytest.mark.django_db(transaction=True)
def test_a_locked_table_does_not_hold_the_page(api_client):
    """Prometheus abandonne un relevé après 10 s : sans borne, toutes les mesures manqueraient."""
    release, locked = threading.Event(), threading.Event()

    def hold():
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("LOCK TABLE core_outboxevent IN ACCESS EXCLUSIVE MODE")
                locked.set()
                release.wait(timeout=30)
        finally:
            connection.close()

    thread = threading.Thread(target=hold)
    thread.start()
    try:
        assert locked.wait(timeout=10)
        started = monotonic()
        values = page(api_client)
        elapsed = monotonic() - started
    finally:
        release.set()
        thread.join(timeout=10)

    assert elapsed < 5
    assert values["boutik_backlog_up"] == 0


@pytest.mark.django_db(transaction=True)
def test_the_time_limit_does_not_outlive_the_reading():
    """Sinon les requêtes suivantes de la même connexion seraient coupées à 2 secondes."""

    def limit():
        with connection.cursor() as cursor:
            cursor.execute("SHOW statement_timeout")
            return cursor.fetchone()[0]

    before = limit()
    assert backlog_metrics.backlog_values()["boutik_backlog_up"] == 1
    assert limit() == before != backlog_metrics.STATEMENT_TIMEOUT


def test_an_unreachable_database_is_asked_only_once(api_client, monkeypatch):
    calls = []

    def unreachable():
        calls.append(1)
        raise OperationalError("délai dépassé")

    monkeypatch.setattr(backlog_metrics, "_SOURCES", {"a": unreachable, "b": unreachable})

    assert page(api_client)["boutik_backlog_up"] == 0
    assert len(calls) == 1


def test_a_refused_client_costs_no_query(api_client, settings, django_assert_num_queries):
    settings.METRICS_ALLOWED_NETWORKS = ["10.0.0.0/8"]
    with django_assert_num_queries(0):
        assert api_client.get("/metrics", REMOTE_ADDR="203.0.113.9").status_code == 403


def test_the_alert_rules_use_exposed_metrics_and_the_agreed_thresholds(api_client):
    groups = yaml.safe_load(RULES.read_text())["groups"]
    rules = {rule["alert"]: rule["expr"] for group in groups for rule in group["rules"]}
    exposed = {name.split("{")[0] for name in page(api_client)}  # sans les étiquettes

    for expr in rules.values():
        names = set(re.findall(r"boutik_\w+", expr))
        assert names and names <= exposed, expr
    assert rules["PurgeCompteSupprimeEnRetard"].endswith("> 86400")
    assert rules["EvenementsEnAttente"].endswith("> 900")
    assert rules["EvenementsEnEchec"].endswith("> 0")


def test_a_failure_of_the_measures_raises_its_own_alert():
    groups = yaml.safe_load(RULES.read_text())["groups"]
    rules = {rule["alert"]: rule for group in groups for rule in group["rules"]}

    blind = rules.pop("MesuresIndisponibles")
    assert blind["expr"] == "absent(boutik_backlog_up) or boutik_backlog_up == 0"
    assert blind["for"] == "5m"
    # Une mesure qui disparaît ne « résout » pas une alerte avant que l'aveuglement soit signalé.
    assert {rule["keep_firing_for"] for rule in rules.values()} == {"15m"}
