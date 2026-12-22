"""Factories des médias (BE-002-b) : mêmes règles qu'en production, machine d'états comprise."""

import pytest

from apps.accounts.models import User
from apps.listings.models import Media
from apps.listings.tests.factories import MediaFactory, ReadyMediaFactory

pytestmark = pytest.mark.django_db


def test_media_factory_builds_a_pending_media_owned_by_a_verified_pro():
    media = MediaFactory()
    assert Media.objects.get() == media
    assert media.status == Media.Status.PENDING
    assert media.original_key == f"uploads/{media.owner_id}/{media.id}"
    assert media.owner.role == User.Role.PRO
    assert media.owner.is_phone_verified


def test_ready_media_factory_goes_through_the_state_machine(monkeypatch):
    transitions = []
    original = Media.transition_to

    def spy(self, target):
        transitions.append(target)
        original(self, target)

    monkeypatch.setattr(Media, "transition_to", spy)
    media = ReadyMediaFactory()
    media.refresh_from_db()
    assert transitions == [Media.Status.UPLOADED, Media.Status.READY]
    assert media.status == Media.Status.READY
    assert (media.width, media.height) == (1600, 1200)
