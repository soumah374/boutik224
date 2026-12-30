"""Interrogation de secours (BE-049) : une commande sans notification est mise à jour."""

import logging
from datetime import timedelta

import pytest
import responses
from django.conf import settings as django_settings
from django.utils import timezone
from freezegun import freeze_time

from apps.core.models import OutboxEvent
from apps.payments import services, status_checks, tasks
from apps.payments.models import PaymentAnomaly, PaymentOrder

from . import momo, orange
from .factories import PaymentOrderFactory
from .threads import together

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _configured(settings):
    orange.configure(settings)
    momo.configure(settings)


@pytest.fixture
def http():
    with responses.RequestsMock(assert_all_requests_are_fired=False) as mock:
        yield mock


def pending(minutes=3, reference="P1", **kwargs):
    """Commande lancée il y a `minutes`."""
    now = timezone.now()
    with freeze_time(now - timedelta(minutes=minutes)):
        order = PaymentOrderFactory(**kwargs)
        services.mark_pending(order.pk, initiation_reference=reference)
    return order


def status_calls(http):
    return [c for c in http.calls if c.request.url == orange.STATUS_URL]


def reload(order):
    order.refresh_from_db()
    return order


def test_a_payment_without_notification_is_found_once(http):
    order = pending()
    orange.mock_status(http, order)

    tasks.check_pending_payments()
    tasks.check_pending_payments()

    assert reload(order).status == "paid"
    assert OutboxEvent.objects.filter(event_type="payment.order_paid").count() == 1
    assert len(status_calls(http)) == 1


def test_mtn_momo_is_checked_too(http):
    order = pending(reference="3f1c1f6e-0000-4000-8000-000000000001", operator="mtn_momo")
    momo.mock_status(http, order)

    tasks.check_pending_payments()

    assert reload(order).status == "paid"


def test_nothing_is_asked_during_the_first_two_minutes(http):
    pending(minutes=1)
    tasks.check_pending_payments()
    assert not http.calls


def test_a_refused_payment_fails(http):
    order = pending()
    orange.mock_status(http, order, status="FAILED")
    tasks.check_pending_payments()
    assert reload(order).status == "failed"


def test_an_expired_order_paid_late_is_recovered(http):
    order = pending(minutes=20)
    services.expire_due_orders()
    assert reload(order).status == "expired"
    orange.mock_status(http, order)

    tasks.check_pending_payments()

    assert (reload(order).status, order.paid_late) == ("paid", True)


def test_an_unsettled_order_is_asked_again_less_and_less(http):
    order = pending()
    orange.mock_status(http, order, status="PENDING")
    now = timezone.now()
    asked = []
    for minutes in (0, 1, 2, 60, 61, 120, 60 * 30, 60 * 31, 60 * 37):
        with freeze_time(now + timedelta(minutes=minutes)):
            before = len(status_calls(http))
            tasks.check_pending_payments()
            if len(status_calls(http)) > before:
                asked.append(minutes)
    assert asked == [0, 2, 60, 120, 60 * 30, 60 * 37]


def test_an_old_order_is_given_up_and_forgets_its_token(http, caplog):
    order = pending(minutes=60 * 24 * 8)
    services.expire_due_orders()
    type(order).objects.filter(pk=order.pk).update(next_check_at=timezone.now() - timedelta(1))

    with caplog.at_level(logging.WARNING):
        tasks.check_pending_payments()

    assert not http.calls
    assert (reload(order).status, order.initiation_reference) == ("expired", "")
    assert f"payment_check_given_up order={order.pk}" in caplog.text


def test_orders_that_cannot_be_asked_are_left_alone(http, settings):
    pending(reference="")
    paid = pending(reference="P2")
    services.mark_paid(paid.pk, amount=paid.amount, provider_reference="T1")
    settings.MTN_MOMO_API_KEY = ""
    unconfigured = pending(reference="P3", operator="mtn_momo")

    tasks.check_pending_payments()

    assert not http.calls
    assert reload(unconfigured).next_check_at is None


def test_one_incoherent_order_does_not_stop_the_others(http):
    first, second = pending(minutes=5), pending(reference="P2")
    http.add(responses.POST, orange.TOKEN_URL, json={"access_token": "jeton-factice"})
    for order, amount in ((first, 1), (second, second.amount)):
        body = {"status": "SUCCESS", "order_id": f"BTK-{order.pk}", "txnid": f"T{order.pk}"}
        http.add(responses.POST, orange.STATUS_URL, json={**body, "amount": amount})

    tasks.check_pending_payments()

    assert (reload(first).status, reload(second).status) == ("pending", "paid")
    assert PaymentAnomaly.objects.get().order_id == first.pk


def test_an_operator_out_of_order_is_left_alone_until_the_next_pass(http):
    for index in range(6):
        pending(reference=f"P{index}")
    http.add(responses.POST, orange.TOKEN_URL, status=500)

    tasks.check_pending_payments()

    assert len(http.calls) == status_checks.MAX_FAILURES
    assert PaymentOrder.objects.filter(status="pending").count() == 6


def test_a_pass_stops_after_its_time_budget(http, monkeypatch):
    pending(), pending(reference="P2")
    monkeypatch.setattr(status_checks, "PASS_SECONDS", 0)
    tasks.check_pending_payments()
    assert not http.calls


@pytest.mark.django_db(transaction=True)
def test_two_workers_ask_once(http):
    order = pending()
    orange.mock_status(http, order, status="PENDING")
    together(tasks.check_pending_payments, tasks.check_pending_payments)
    assert len(status_calls(http)) == 1


def test_beat_runs_the_checks_and_the_daily_report():
    scheduled = {entry["task"] for entry in django_settings.CELERY_BEAT_SCHEDULE.values()}
    assert {tasks.check_pending_payments.name, tasks.report_yesterday.name} <= scheduled


# --------------------------------------------------------------------- suites de la revue QA
def queue_mtn(http, count, **answer):
    """`count` commandes MTN dont la demande est inconnue de l'opérateur, puis une saine."""
    momo.mock_token(http)
    for index in range(count):
        reference = f"3f1c1f6e-0000-4000-8000-{index:012d}"
        pending(minutes=10, reference=reference, operator="mtn_momo")
        http.add(responses.GET, f"{momo.REQUEST_URL}/{reference}", **answer)
    healthy = pending(reference="3f1c1f6e-0000-4000-8000-999999999999", operator="mtn_momo")
    momo.mock_status(http, healthy)
    return healthy


@pytest.mark.parametrize("answer", [{"status": 404}, {"status": 400}, {"json": {"status": "?"}}])
def test_orders_unknown_to_the_operator_are_not_an_outage(http, caplog, answer):
    healthy = queue_mtn(http, 5, **answer)

    tasks.check_pending_payments()

    assert reload(healthy).status == "paid"
    assert "payment_operator_unavailable" not in caplog.text


@pytest.mark.parametrize("answer", [{"status": 503}, {"status": 401}, {"body": "<html>"}])
def test_an_outage_on_the_status_itself_stops_the_pass(http, caplog, answer):
    healthy = queue_mtn(http, 5, **answer)

    tasks.check_pending_payments()

    assert reload(healthy).status == "pending"
    assert "payment_operator_unavailable" in caplog.text


def test_failures_must_follow_each_other(http):
    orders = [pending(minutes=9 - i, reference=f"P{i}") for i in range(6)]
    http.add(responses.POST, orange.TOKEN_URL, json={"access_token": "jeton-factice"})
    for index, order in enumerate(orders):
        body = {"status": "PENDING", "order_id": f"BTK-{order.pk}"}
        broken = index in (0, 1, 3, 4)
        http.add(responses.POST, orange.STATUS_URL, json=body, status=500 if broken else 200)

    tasks.check_pending_payments()

    assert len(status_calls(http)) == 6


def test_an_unexpected_error_does_not_stop_the_pass(http, monkeypatch, caplog):
    first, second = pending(minutes=5), pending(reference="P2")
    real = services.refresh_order_status

    def fragile(order_id):
        if order_id == first.pk:
            raise ZeroDivisionError("détail à ne pas écrire")
        return real(order_id)

    monkeypatch.setattr(services, "refresh_order_status", fragile)
    orange.mock_status(http, second)
    tasks.check_pending_payments()

    assert reload(second).status == "paid"
    assert "ZeroDivisionError" in caplog.text
    assert "détail" not in caplog.text


def test_a_known_anomaly_is_asked_once_a_day(http):
    order = pending()
    orange.mock_status(http, order, amount=5)
    now = timezone.now()
    for hours in (0, 1, 7, 23, 25):
        with freeze_time(now + timedelta(hours=hours)):
            tasks.check_pending_payments()
    assert len(status_calls(http)) == 2


def test_an_old_order_never_asked_is_asked_before_being_given_up(http):
    order = pending(minutes=60 * 24 * 8)
    services.expire_due_orders()
    orange.mock_status(http, order)
    tasks.check_pending_payments()
    assert reload(order).status == "paid"


def test_giving_up_only_touches_expired_orders(http, settings):
    settings.PAYMENT_CHECK_MAX_DAYS = 1
    order = pending(minutes=60 * 24 * 2)  # encore « en attente » : l'expiration n'est pas passée
    type(order).objects.filter(pk=order.pk).update(next_check_at=timezone.now() - timedelta(1))
    tasks.check_pending_payments()
    assert reload(order).initiation_reference == "P1"


def test_a_late_queue_does_not_pile_up_passes():
    entry = django_settings.CELERY_BEAT_SCHEDULE["payments-check-pending"]
    assert entry["options"] == {"expires": 60}


def test_an_old_order_is_not_given_up_on_the_first_silence(http):
    order = pending(minutes=60 * 24 * 8)
    services.expire_due_orders()
    http.add(responses.POST, orange.TOKEN_URL, status=500)
    tasks.check_pending_payments()
    assert reload(order).initiation_reference == "P1"
