"""Chaque app qui a des modèles fournit ses factories (BE-002-a, B2)."""

import importlib

import pytest
from django.apps import apps as django_apps

from apps.core.models import OutboxEvent, ProcessedEvent, SmsLog
from apps.core.tests.factories import OutboxEventFactory, ProcessedEventFactory, SmsLogFactory

APPS_WITH_MODELS = [
    config.label
    for config in django_apps.get_app_configs()
    if config.name.startswith("apps.") and any(True for _ in config.get_models())
]


@pytest.mark.parametrize("label", APPS_WITH_MODELS)
def test_every_app_with_models_has_a_factories_module(label):
    module = importlib.import_module(f"apps.{label}.tests.factories")
    assert any(name.endswith("Factory") for name in dir(module)), label


@pytest.mark.django_db
def test_outbox_event_factory_builds_a_pending_event():
    event = OutboxEventFactory()
    assert OutboxEvent.objects.get() == event
    assert event.published_at is None
    assert event.attempts == 0


@pytest.mark.django_db
def test_outbox_event_factory_generates_distinct_uids():
    assert OutboxEventFactory().uid != OutboxEventFactory().uid


@pytest.mark.django_db
def test_processed_event_factory_is_unique_per_consumer():
    first, second = ProcessedEventFactory(), ProcessedEventFactory()
    assert ProcessedEvent.objects.count() == 2
    assert (first.event_id, first.consumer) != (second.event_id, second.consumer)


@pytest.mark.django_db
def test_sms_log_factory_never_stores_a_clear_number():
    log = SmsLogFactory()
    assert SmsLog.objects.get() == log
    assert len(log.recipient_hash) == 64
    assert "+224" not in log.recipient_hash + log.recipient_hint
