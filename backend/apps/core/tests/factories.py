"""Factories des modèles du module core (BE-002-a)."""

import uuid

import factory
from factory.django import DjangoModelFactory

from apps.core.crypto import blind_index
from apps.core.models import OutboxEvent, ProcessedEvent, SmsLog


class OutboxEventFactory(DjangoModelFactory):
    class Meta:
        model = OutboxEvent

    event_type = "test.event"
    payload = factory.LazyFunction(dict)


class ProcessedEventFactory(DjangoModelFactory):
    class Meta:
        model = ProcessedEvent

    event_id = factory.LazyFunction(uuid.uuid4)
    consumer = factory.Sequence(lambda n: f"consumer-{n}")


class SmsLogFactory(DjangoModelFactory):
    """Journal d'envoi : l'empreinte du destinataire, jamais le numéro en clair."""

    class Meta:
        model = SmsLog

    purpose = "otp"
    provider = "memory"
    status = "queued"
    recipient_hash = factory.Sequence(lambda n: blind_index(f"+22462200{n:04d}"))
    recipient_hint = "**56"
    attempts = factory.LazyFunction(list)
