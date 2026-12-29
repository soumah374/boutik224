"""Contestation par le client et décision de modération (BE-033, F-62)."""

import logging

import pytest
from freezegun import freeze_time

from apps.accounts import services as account_services
from apps.accounts.tests.factories import ModeratorFactory
from apps.core.models import OutboxEvent
from apps.trust import services

from .factories import ConfirmedTransactionFactory, TransactionFactory
from .helpers import URL, client_for, make_client
from .sms_helpers import dispute_url

pytestmark = pytest.mark.django_db

REASON = "Je ne suis jamais allé dans cette boutique."


def disputes():
    from apps.trust.models import Dispute

    return Dispute.objects


def confirmed(at: str = "2026-12-28T10:00:00Z"):
    with freeze_time(at):
        return ConfirmedTransactionFactory()


def dispute(subject, user=None, reason=REASON):
    return client_for(user or subject.client).post(
        dispute_url(subject.pk), {"reason": reason}, format="json"
    )


def test_client_disputes_within_seven_days_without_cancelling(caplog):
    subject = confirmed()
    with freeze_time("2027-01-04T10:00:00Z"), caplog.at_level(logging.DEBUG):
        response = dispute(subject, reason=f"  {REASON} Appelez le 622 12 34 56 ")
    assert response.status_code == 201, response.content
    assert response.json() == {
        "transaction_id": subject.pk,
        "status": "open",
        "created_at": "2027-01-04T10:00:00Z",
    }
    stored = disputes().get()
    assert stored.reason.startswith(REASON)
    assert "622 12 34 56" not in stored.reason
    assert REASON not in caplog.text
    subject.refresh_from_db()
    assert subject.status == "confirmed"
    assert not OutboxEvent.objects.filter(event_type="transaction.cancelled").exists()
    (row,) = client_for(subject.client).get(URL).json()["results"]
    assert row["dispute_status"] == "open"


def test_dispute_after_seven_days_is_refused():
    subject = confirmed()
    with freeze_time("2027-01-04T10:00:01Z"):
        response = dispute(subject)
    assert response.status_code == 409
    assert response.json()["code"] == "dispute_window_closed"
    assert not disputes().exists()


def test_one_dispute_per_transaction():
    subject = ConfirmedTransactionFactory()
    assert dispute(subject).status_code == 201
    response = dispute(subject)
    assert response.status_code == 409
    assert response.json()["code"] == "dispute_exists"


def test_only_a_confirmed_transaction_can_be_disputed():
    response = dispute(TransactionFactory())
    assert response.status_code == 409
    assert response.json()["code"] == "not_disputable"


def test_only_the_client_of_the_transaction_may_dispute():
    subject = ConfirmedTransactionFactory()
    assert client_for().post(dispute_url(subject.pk), {"reason": REASON}).status_code == 401
    assert dispute(subject, user=make_client()).status_code == 404
    assert dispute(subject, user=subject.shop.owner).status_code == 404
    assert not disputes().exists()


@pytest.mark.parametrize("reason", ["", "   ", "\u200b\u200b", "x" * 501])
def test_reason_is_required_and_bounded(reason):
    response = dispute(ConfirmedTransactionFactory(), reason=reason)
    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"


def opened():
    subject = ConfirmedTransactionFactory()
    return subject, services.open_dispute(subject.client, subject.pk, REASON)


def test_accepted_dispute_cancels_and_publishes():
    subject, item = opened()
    moderator = ModeratorFactory()
    services.decide_dispute(item.pk, accepted=True, moderator=moderator)
    subject.refresh_from_db()
    item.refresh_from_db()
    assert (subject.status, item.status, item.decided_by_id) == (
        "cancelled",
        "accepted",
        moderator.pk,
    )
    assert item.decided_at is not None
    event = OutboxEvent.objects.get(event_type="transaction.cancelled")
    assert event.payload == {
        "version": 1,
        "transaction_id": subject.pk,
        "shop_id": subject.shop_id,
        "client_id": subject.client_id,
    }


def test_rejected_dispute_keeps_the_transaction():
    subject, item = opened()
    services.decide_dispute(item.pk, accepted=False, moderator=ModeratorFactory())
    subject.refresh_from_db()
    assert subject.status == "confirmed"
    assert not OutboxEvent.objects.filter(event_type="transaction.cancelled").exists()


@pytest.mark.parametrize("first", [True, False])
@pytest.mark.parametrize("second", [True, False])
def test_a_decision_is_final(first, second):
    from apps.trust.errors import InvalidDisputeTransitionError

    _, item = opened()
    moderator = ModeratorFactory()
    services.decide_dispute(item.pk, accepted=first, moderator=moderator)
    with pytest.raises(InvalidDisputeTransitionError):
        services.decide_dispute(item.pk, accepted=second, moderator=moderator)


def test_decision_is_reserved_to_staff():
    from apps.trust.errors import ModerationForbiddenError

    subject, item = opened()
    with pytest.raises(ModerationForbiddenError):
        services.decide_dispute(item.pk, accepted=True, moderator=subject.client)
    subject.refresh_from_db()
    assert subject.status == "confirmed"


def test_cancellation_is_rolled_back_when_the_event_cannot_be_written(monkeypatch):
    subject, item = opened()

    def fail(*args, **kwargs):
        raise RuntimeError("outbox indisponible")

    monkeypatch.setattr(services, "publish_event", fail)
    with pytest.raises(RuntimeError):
        services.decide_dispute(item.pk, accepted=True, moderator=ModeratorFactory())
    subject.refresh_from_db()
    item.refresh_from_db()
    assert (subject.status, item.status) == ("confirmed", "open")


def test_account_deletion_erases_the_reason():
    subject, item = opened()
    account_services.anonymize_account(subject.client)
    item.refresh_from_db()
    assert item.reason == ""
    assert item.status == "open"


def test_deciding_an_unknown_dispute_is_a_business_error():
    from apps.trust.errors import TransactionNotFoundError

    with pytest.raises(TransactionNotFoundError):
        services.decide_dispute(999_999, accepted=True, moderator=ModeratorFactory())
