"""Un paiement confirmé alors que la commune visée est désactivée est à rembourser (BE-062).

Décision de l'utilisateur du 2026-12-31 (QA M1) : aucun boost ne démarre ni n'est prolongé, la
commande reste « payée » et attend le remboursement, même si la commune est réactivée."""

import threading
from datetime import timedelta

import pytest
import responses
from django.db import connection
from django.utils import timezone
from freezegun import freeze_time

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.core.exceptions import DomainError
from apps.core.models import OutboxEvent
from apps.listings import boost_services
from apps.listings.models import Listing
from apps.payments import boosts, services, tasks
from apps.payments.models import BoostState, PaymentOrder, Product
from apps.referentials import write_services
from apps.referentials.models import Commune
from apps.referentials.tests.factories import CommuneFactory

from . import orange
from .boost_helpers import (
    boosted,
    confirm,
    deliver_paid,
    order_for,
    reload,
    reload_order,
    sweep,
)
from .factories import PaymentOrderFactory
from .helpers import published_listing

pytestmark = pytest.mark.django_db

_Status = PaymentOrder.Status


def later(**delta):
    return freeze_time(timezone.now() + timedelta(**delta))


def deactivate(zone):
    write_services.update("commune", zone.code, is_active=False)


def reactivate(zone):
    write_services.update("commune", zone.code, is_active=True)


def expired(order):
    with later(minutes=20):
        services.expire_due_orders()


def failed(order):
    services.mark_failed(order.pk)


def unswept(order):
    """Échue, la tâche d'expiration n'est pas passée."""


def late_order(zone, close=expired, listing=None):
    """Commande qui ne bloque plus, commune désactivée ensuite."""
    listing = listing or published_listing()
    order = order_for(listing, zone)
    close(order)
    with later(minutes=20):
        deactivate(zone)
    return listing, order


def admin_user():
    return UserFactory(role=User.Role.ADMIN, is_staff=True)


def refunds_announced() -> int:
    return OutboxEvent.objects.filter(event_type="payment.boost_refund_due").count()


def assert_to_refund(order, listing):
    order = reload_order(order)
    assert order.status == _Status.PAID
    assert order.refund_due_at is not None
    assert boosts.boost_state(order) == BoostState.TO_REFUND
    listing = reload(listing)
    assert (listing.status, listing.boosted_until) == (Listing.Status.PUBLISHED, None)
    assert refunds_announced() == 1


@pytest.mark.parametrize("close", [expired, failed, unswept])
def test_a_late_payment_in_a_deactivated_commune_is_to_refund(close):
    zone = CommuneFactory()
    listing, order = late_order(zone, close)

    with later(minutes=21):
        confirm(order)
        assert reload_order(order).refund_due_at is not None  # dès la confirmation
        deliver_paid(order)
        sweep()

    assert_to_refund(order, listing)
    assert reload_order(order).paid_late
    assert boosts.mark_refunded(admin_user(), order.pk).status == _Status.REFUNDED


@pytest.mark.parametrize("path", ["webhook", "status_check"])
def test_every_confirmation_path_marks_the_order(settings, api_client, path):
    orange.configure(settings)
    zone = CommuneFactory()
    listing = published_listing()
    order = order_for(listing, zone)
    services.mark_pending(
        order.pk, initiation_reference=orange.PAY_TOKEN, notification_token=orange.NOTIF_TOKEN
    )
    with later(minutes=20):
        services.expire_due_orders()
        deactivate(zone)

    with later(minutes=25), responses.RequestsMock() as http:
        orange.mock_status(http, order)
        if path == "webhook":
            assert orange.deliver(api_client, order).status_code == 200
        else:
            tasks.check_pending_payments()
        deliver_paid(order)

    assert_to_refund(order, listing)


def test_a_late_renewal_does_not_extend():
    zone = CommuneFactory()
    listing, _ = boosted(zone)
    renewal = order_for(listing, zone)
    before = reload(listing).boosted_until
    with later(days=8):
        sweep()
        deactivate(zone)
        confirm(renewal)
        deliver_paid(renewal)
        sweep()

    assert reload_order(renewal).refund_due_at is not None
    assert reload(listing).boosted_until in (None, before)
    assert reload(listing).status == Listing.Status.PUBLISHED


def test_reactivating_before_the_refund_starts_nothing():
    zone = CommuneFactory()
    listing, order = late_order(zone)
    with later(minutes=21):
        confirm(order)
        reactivate(zone)
        deliver_paid(order)  # l'événement n'est traité qu'après la réactivation
        sweep()

    assert_to_refund(order, listing)


def test_a_replayed_confirmation_changes_nothing():
    zone = CommuneFactory()
    listing, order = late_order(zone)
    with later(minutes=21):
        confirm(order)
    first = reload_order(order).refund_due_at

    with later(minutes=40):
        confirm(order)
        deliver_paid(order)
        deliver_paid(order)
        sweep()

    assert reload_order(order).refund_due_at == first
    assert_to_refund(order, listing)


def test_an_unmarked_paid_order_is_refused_at_start_and_a_running_boost_is_left_alone():
    """Filet au démarrage : commande confirmée par une instance pas encore à jour."""
    zone = CommuneFactory()
    listing, _ = boosted(zone)
    renewal = order_for(listing, zone)
    confirm(renewal)
    before = reload(listing)
    Commune.objects.filter(pk=zone.pk).update(is_active=False)

    deliver_paid(renewal)

    after = reload(listing)
    assert reload_order(renewal).refund_due_at is not None
    assert (after.status, after.boosted_until) == (Listing.Status.BOOSTED, before.boosted_until)
    assert after.boost_commune_id == zone.pk


def test_a_late_payment_in_an_active_commune_still_boosts():
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    expired(order)

    with later(minutes=21):
        confirm(order)
        deliver_paid(order)

    assert reload_order(order).refund_due_at is None
    assert reload(listing).status == Listing.Status.BOOSTED


def test_an_order_that_is_not_a_boost_is_never_to_refund():
    order = PaymentOrderFactory(product=Product.SUBSCRIPTION, commune=None, target_id=None)
    services.mark_pending(order.pk, initiation_reference="ABO-1")

    confirm(order)

    order = reload_order(order)
    assert (order.status, order.refund_due_at) == (_Status.PAID, None)


# ------------------------------------------------------------------------ concurrence
def in_thread(work):
    """Fil avec sa propre connexion ; renvoie (fil, résultats)."""
    results: list = []

    def run() -> None:
        try:
            results.append(work())
        except DomainError as exc:
            results.append(exc)
        finally:
            connection.close()

    return threading.Thread(target=run), results


def pause_the_deactivation(monkeypatch):
    """La désactivation s'arrête après ses gardes, avant de valider."""
    reached, release = threading.Event(), threading.Event()

    def pause(commune):
        reached.set()
        release.wait(timeout=20)

    guards = write_services.deactivation_guards("commune")
    monkeypatch.setitem(write_services._DEACTIVATION_GUARDS, "commune", [*guards, pause])
    return reached, release


def race(first, reached, release, second):
    """`first` s'arrête à `reached` ; dit si `second` l'a attendu, puis les termine."""
    one, one_result = in_thread(first)
    two, two_result = in_thread(second)
    one.start()
    assert reached.wait(timeout=20)
    two.start()
    two.join(timeout=1.5)
    waited = two.is_alive()
    release.set()
    one.join(timeout=20)
    two.join(timeout=20)
    return waited, one_result, two_result


@pytest.mark.django_db(transaction=True)
def test_a_confirmation_waits_for_a_deactivation_in_progress(monkeypatch):
    zone = CommuneFactory()
    listing = published_listing()
    order = order_for(listing, zone)
    expired(order)
    reached, release = pause_the_deactivation(monkeypatch)

    waited, _, _ = race(lambda: deactivate(zone), reached, release, lambda: confirm(order))

    assert waited
    assert reload_order(order).refund_due_at is not None


@pytest.mark.django_db(transaction=True)
def test_a_deactivation_waits_for_a_confirmation_in_progress_then_is_refused(monkeypatch):
    zone = CommuneFactory()
    order = order_for(published_listing(), zone)
    expired(order)
    reached, release = threading.Event(), threading.Event()
    real_publish = services.publish_event

    def publish_then_hold(event_type, payload):
        real_publish(event_type, payload)
        reached.set()
        release.wait(timeout=20)

    monkeypatch.setattr(services, "publish_event", publish_then_hold)

    waited, _, outcome = race(lambda: confirm(order), reached, release, lambda: deactivate(zone))

    assert waited
    assert getattr(outcome[0], "code", None) == "commune_has_boosts"
    assert Commune.objects.get(pk=zone.pk).is_active
    assert reload_order(order).refund_due_at is None


@pytest.mark.django_db(transaction=True)
def test_a_start_waits_for_a_deactivation_in_progress(monkeypatch):
    """Commande payée sans marque pendant la désactivation (instance pas à jour) : le démarrage
    attend la validation puis refuse."""
    zone = CommuneFactory()
    listing = published_listing()
    order = order_for(listing, zone)
    expired(order)  # sinon la désactivation serait refusée
    reached, release = pause_the_deactivation(monkeypatch)

    def pay_without_lock_then_start():
        PaymentOrder.objects.filter(pk=order.pk).update(
            status=_Status.PAID, paid_at=timezone.now(), receipt_number="REC-TEST"
        )
        boosts.activate_boost(order.pk)

    waited, _, _ = race(lambda: deactivate(zone), reached, release, pay_without_lock_then_start)

    assert waited
    assert reload_order(order).refund_due_at is not None
    assert boost_services.current_boost(listing.pk) is None
