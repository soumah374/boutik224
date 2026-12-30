"""BE-021-e : arriérés exposés sur /metrics, et règles d'alerte livrées avec le code."""

import re
import uuid
from datetime import timedelta

import pytest
import yaml
from django.conf import settings as django_settings
from django.db import DatabaseError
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


def test_a_refused_client_costs_no_query(api_client, settings, django_assert_num_queries):
    settings.METRICS_ALLOWED_NETWORKS = ["10.0.0.0/8"]
    with django_assert_num_queries(0):
        assert api_client.get("/metrics", REMOTE_ADDR="203.0.113.9").status_code == 403


def test_the_alert_rules_use_exposed_metrics_and_the_agreed_thresholds(api_client):
    groups = yaml.safe_load(RULES.read_text())["groups"]
    rules = {rule["alert"]: rule["expr"] for group in groups for rule in group["rules"]}
    exposed = set(page(api_client))

    for expr in rules.values():
        names = set(re.findall(r"boutik_\w+", expr))
        assert names and names <= exposed, expr
    assert rules["PurgeCompteSupprimeEnRetard"].endswith("> 86400")
    assert rules["EvenementsEnAttente"].endswith("> 900")
    assert rules["EvenementsEnEchec"].endswith("> 0")
