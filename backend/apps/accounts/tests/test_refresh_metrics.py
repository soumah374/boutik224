"""BE-013-b : compteurs des rejeux acceptés et des réutilisations détectées."""

import pytest
from prometheus_client import REGISTRY

from .session_helpers import login, refresh

pytestmark = pytest.mark.django_db

REPLAY = "boutik_refresh_replay_accepted_total"
REUSE = "boutik_refresh_reuse_detected_total"


def counts() -> tuple[float, float]:
    """(rejeux acceptés, réutilisations) ; le compteur doit exister, même à zéro."""
    replay, reuse = (REGISTRY.get_sample_value(name) for name in (REPLAY, REUSE))
    assert replay is not None and reuse is not None
    return replay, reuse


def test_a_normal_rotation_counts_nothing(api_client, sms_outbox):
    token = login(api_client, sms_outbox)["refresh"]
    before = counts()
    assert refresh(api_client, token).status_code == 200
    assert counts() == before


def test_each_accepted_replay_is_counted(api_client, sms_outbox):
    token = login(api_client, sms_outbox)["refresh"]
    refresh(api_client, token)
    replay, reuse = counts()
    assert refresh(api_client, token).status_code == 200
    assert refresh(api_client, token).status_code == 200
    assert counts() == (replay + 2, reuse)


def test_a_detected_reuse_is_counted_once(api_client, sms_outbox, settings):
    settings.REFRESH_REUSE_GRACE_SECONDS = 0
    token = login(api_client, sms_outbox)["refresh"]
    refresh(api_client, token)
    replay, reuse = counts()
    assert refresh(api_client, token).status_code == 401
    assert counts() == (replay, reuse + 1)
    # appareil déjà révoqué : simple refus, pas une nouvelle détection
    assert refresh(api_client, token).status_code == 401
    assert counts() == (replay, reuse + 1)


def test_counters_carry_no_label(api_client, sms_outbox):
    names = {REPLAY, REUSE}
    samples = [s for family in REGISTRY.collect() for s in family.samples if s.name in names]
    assert {s.name for s in samples} == names
    assert all(s.labels == {} for s in samples)
