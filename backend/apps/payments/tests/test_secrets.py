"""Secrets de l'opérateur : chiffrés, jamais exposés, effacés une fois inutiles (BE-046)."""

import pytest
import responses
from django.db import connection
from django.utils import timezone

from apps.accounts.key_rotation import encrypted_columns
from apps.payments import services
from apps.payments.errors import OrderExpiredError, PaymentReferenceConflictError

from . import orange
from .factories import PaymentOrderFactory
from .helpers import ORDERS_URL

pytestmark = pytest.mark.django_db


def _started():
    order = PaymentOrderFactory()
    services.mark_pending(
        order.pk,
        initiation_reference=orange.PAY_TOKEN,
        payment_url=orange.PAY_PAGE,
        notification_token=orange.NOTIF_TOKEN,
    )
    order.refresh_from_db()
    return order


def _expire(order):
    """Par la vraie tâche : la commande est réellement `expired`, pas seulement en retard."""
    type(order).objects.filter(pk=order.pk).update(expires_at=timezone.now())
    services.expire_due_orders()
    order.refresh_from_db()
    assert order.status == "expired"


def _raw(order):
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT initiation_reference, payment_url, initiation_fingerprint, "
            "notification_fingerprint FROM payments_paymentorder WHERE id = %s",
            [order.pk],
        )
        return cursor.fetchone()


def test_secrets_are_encrypted_at_rest_and_the_notification_token_is_only_hashed():
    order = _started()

    stored = _raw(order)

    assert order.initiation_reference == orange.PAY_TOKEN
    assert order.payment_url == orange.PAY_PAGE
    for secret in (orange.PAY_TOKEN, orange.NOTIF_TOKEN, orange.PAY_PAGE):
        assert secret not in "".join(stored)
    assert len(stored[3]) == 64


def test_the_encrypted_columns_follow_the_key_rotation():
    names = {f"{model._meta.label}.{field.name}" for model, field in encrypted_columns()}

    assert {
        "payments.PaymentOrder.initiation_reference",
        "payments.PaymentOrder.payment_url",
    } <= names


def test_no_api_answer_shows_the_payment_token(api_client):
    order = _started()
    api_client.force_authenticate(order.buyer)
    services.mark_paid(order.pk, amount=order.amount, provider_reference="T1")

    answers = [
        api_client.get(f"{ORDERS_URL}{order.pk}/"),
        api_client.get(f"{ORDERS_URL}{order.pk}/receipt/"),
    ]

    assert all(orange.PAY_TOKEN not in a.content.decode() for a in answers)


@pytest.mark.parametrize("final", ["paid", "failed"])
def test_secrets_are_erased_once_nothing_remains_to_ask(final):
    order = _started()

    if final == "paid":
        services.mark_paid(order.pk, amount=order.amount, provider_reference="T1")
    else:
        services.mark_failed(order.pk)

    assert _raw(order)[:2] == (None, None)
    assert _raw(order)[2]  # empreinte gardée : unicité et reconnaissance du même débit


def test_an_expired_order_keeps_its_token_until_the_operator_settles_it():
    order = _started()
    type(order).objects.filter(pk=order.pk).update(expires_at=timezone.now())

    services.expire_due_orders()

    order.refresh_from_db()
    assert (order.status, order.initiation_reference) == ("expired", orange.PAY_TOKEN)


def test_an_expired_order_refused_by_the_operator_forgets_its_token(settings):
    orange.configure(settings)
    order = _started()
    _expire(order)
    with responses.RequestsMock() as http:
        orange.mock_status(http, order, status="FAILED")
        services.refresh_order_status(order.pk)

    order.refresh_from_db()
    assert order.status == "expired"
    assert _raw(order)[:2] == (None, None)


def test_a_reference_arriving_after_expiry_is_still_recorded():
    order = PaymentOrderFactory()
    services.mark_pending(order.pk)
    _expire(order)

    with pytest.raises(OrderExpiredError):
        services.mark_pending(order.pk, initiation_reference=orange.PAY_TOKEN)

    order.refresh_from_db()
    assert (order.status, order.initiation_reference) == ("expired", orange.PAY_TOKEN)


@pytest.mark.parametrize(
    "second", [{"notification_token": "autre-jeton-0123456789"}, {"initiation_reference": "P2"}]
)
def test_a_stored_secret_never_changes(second):
    order = _started()

    with pytest.raises(PaymentReferenceConflictError):
        services.mark_pending(order.pk, **second)


def test_a_notification_token_of_another_order_is_refused():
    _started()

    with pytest.raises(PaymentReferenceConflictError):
        services.mark_pending(PaymentOrderFactory().pk, notification_token=orange.NOTIF_TOKEN)


def test_an_encrypted_secret_cannot_be_searched_by_value():
    from django.core.exceptions import FieldError

    from apps.payments.models import PaymentOrder

    with pytest.raises(FieldError):
        PaymentOrder.objects.filter(initiation_reference=orange.PAY_TOKEN)
    assert not PaymentOrder.objects.filter(initiation_reference__isnull=False).exists()
