"""Une commune ne se désactive pas tant qu'un boost payé, ou encore payable, la vise (BE-062).

Décision de l'utilisateur du 2026-12-31 : le temps payé ne doit pas courir sans effet."""

import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone
from freezegun import freeze_time

from apps.core.exceptions import DomainError
from apps.listings import boost_services
from apps.listings.models import Listing
from apps.payments import boosts, services
from apps.payments.errors import InvalidOrderError
from apps.payments.models import PaymentOrder
from apps.payments.tests.boost_helpers import (
    boosted,
    confirm,
    deliver_paid,
    order_for,
    reload,
)
from apps.payments.tests.helpers import published_listing
from apps.referentials import write_services
from apps.referentials.errors import ReferenceNotFoundError
from apps.referentials.models import AdminManagedCode, Commune
from apps.referentials.tests.factories import CommuneFactory, QuartierFactory
from apps.shops.models import Shop

from .referential_helpers import act, staff, trace

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin():
    return staff()


def deactivate(admin, commune):
    return act(admin, "commune", commune.code, "deactivate")


def later(**delta):
    return freeze_time(timezone.now() + timedelta(**delta))


def assert_refused(admin, commune, count=1):
    response = deactivate(admin, commune)

    assert response.status_code == 409, response.json()
    assert response.json()["code"] == "commune_has_boosts"
    assert response.json()["details"] == {"boosts": count}
    commune.refresh_from_db()
    assert commune.is_active
    assert trace() == []
    assert not AdminManagedCode.objects.exists()


def assert_accepted(admin, commune):
    response = deactivate(admin, commune)

    assert response.status_code == 200, response.json()
    commune.refresh_from_db()
    assert not commune.is_active


# ------------------------------------------------------------------ ce qui bloque
def test_a_running_boost_blocks(admin):
    zone = CommuneFactory()
    boosted(zone)

    assert_refused(admin, zone)


def test_a_paused_boost_blocks_even_long_after_its_planned_end(admin):
    zone = CommuneFactory()
    listing, _ = boosted(zone)
    boost_services.pause(listing)
    Shop.objects.filter(pk=listing.shop_id).update(status=Shop.Status.SUSPENDED)

    with later(days=60):
        assert_refused(admin, zone)


def test_the_boost_of_a_sold_listing_blocks_until_its_end(admin):
    """Le temps court encore : une remise en vente retrouverait le boost."""
    zone = CommuneFactory()
    listing, _ = boosted(zone)
    Listing.objects.filter(pk=listing.pk).update(status=Listing.Status.SOLD)

    assert_refused(admin, zone)


def created(zone):
    return order_for(published_listing(), zone)


def pending(zone):
    return services.mark_pending(created(zone).pk)


def waiting(zone):
    order = created(zone)
    confirm(order)
    return order


@pytest.mark.parametrize("make", [created, pending, waiting])
def test_an_order_that_may_still_start_a_boost_blocks(admin, make):
    zone = CommuneFactory()
    make(zone)

    assert_refused(admin, zone)


def test_every_blocking_boost_is_counted(admin):
    zone = CommuneFactory()
    listing, _ = boosted(zone)
    order_for(listing, zone)  # renouvellement pas encore payé
    created(zone)

    assert_refused(admin, zone, count=3)


# ------------------------------------------------------------------ ce qui ne bloque pas
def failed(zone):
    services.mark_failed(created(zone).pk)


def expired(zone):
    order = created(zone)
    PaymentOrder.objects.filter(pk=order.pk).update(status=PaymentOrder.Status.EXPIRED)


def to_refund(zone):
    order = waiting(zone)
    PaymentOrder.objects.filter(pk=order.pk).update(refund_due_at=timezone.now())


def refunded(zone):
    order = waiting(zone)
    PaymentOrder.objects.filter(pk=order.pk).update(
        status=PaymentOrder.Status.REFUNDED, refund_due_at=timezone.now()
    )


def archived(zone):
    listing, _ = boosted(zone)
    Listing.objects.filter(pk=listing.pk).update(status=Listing.Status.ARCHIVED)


def of_a_closed_shop(zone):
    listing, _ = boosted(zone)
    Shop.objects.filter(pk=listing.shop_id).update(status=Shop.Status.CLOSED)


def elsewhere(zone):
    boosted(CommuneFactory())
    created(CommuneFactory())


@pytest.mark.parametrize(
    "make", [failed, expired, to_refund, refunded, archived, of_a_closed_shop, elsewhere]
)
def test_what_can_no_longer_boost_does_not_block(admin, make):
    zone = CommuneFactory()
    make(zone)

    assert_accepted(admin, zone)


def test_an_order_past_its_payment_delay_does_not_block_before_the_sweep(admin):
    zone = CommuneFactory()
    pending(zone)

    with later(hours=1):
        assert_accepted(admin, zone)


def test_a_finished_boost_does_not_block(admin):
    zone = CommuneFactory()
    boosted(zone)

    with later(days=8):
        assert_accepted(admin, zone)


def test_replaying_on_an_inactive_commune_succeeds(admin):
    zone = CommuneFactory(is_active=False)
    listing = published_listing()
    Listing.objects.filter(pk=listing.pk).update(
        boost_commune=zone, boosted_until=timezone.now() + timedelta(days=1)
    )

    assert deactivate(admin, zone).status_code == 200


def test_quartiers_and_reactivation_are_not_concerned(admin):
    zone = CommuneFactory()
    quartier = QuartierFactory(commune=zone)
    boosted(zone)

    assert act(admin, "quartier", quartier.code, "deactivate").status_code == 200
    assert act(admin, "commune", zone.code, "reactivate").status_code == 200


def test_the_guard_holds_without_the_api():
    """La garde est dans le service d'écriture : pas de seconde voie."""
    zone = CommuneFactory()
    created(zone)

    with pytest.raises(DomainError):
        write_services.update("commune", zone.code, is_active=False)

    zone.refresh_from_db()
    assert zone.is_active


# ------------------------------------------------------------------------ concurrence
def test_a_boost_activated_between_the_two_counts_is_not_missed(admin, monkeypatch):
    """L'activation fait passer le boost de la commande à l'annonce : compter les commandes
    avant les annonces ne le perd jamais."""
    zone = CommuneFactory()
    order = waiting(zone)
    reads: list[str] = []

    def activating_after_first_read(name, real):
        def read(commune_id):
            found = real(commune_id)
            if not reads:
                deliver_paid(order)
            reads.append(name)
            return found

        return read

    monkeypatch.setattr(
        boosts, "_open_orders_in", activating_after_first_read("orders", boosts._open_orders_in)
    )
    monkeypatch.setattr(
        boost_services,
        "count_in_commune",
        activating_after_first_read("listings", boost_services.count_in_commune),
    )

    response = deactivate(admin, zone)

    assert response.status_code == 409, response.json()
    assert reads == ["orders", "listings"]


def in_thread(work):
    """Fil avec sa propre connexion ; renvoie (fil, résultats)."""
    results: list = []

    def run() -> None:
        try:
            results.append(work())
        except (InvalidOrderError, ReferenceNotFoundError, DomainError) as exc:
            results.append(exc)
        finally:
            connection.close()

    return threading.Thread(target=run), results


@pytest.mark.django_db(transaction=True)
def test_an_order_being_created_is_seen_by_the_deactivation(monkeypatch):
    listing = published_listing()
    zone = CommuneFactory()
    first = order_for(published_listing(), CommuneFactory())  # tarif en place
    PaymentOrder.objects.filter(pk=first.pk).delete()
    reached, release = threading.Event(), threading.Event()
    real_check = services.listing_services.check_boostable

    def pause_after_the_commune_was_read(*args):
        reached.set()
        release.wait(timeout=20)
        return real_check(*args)

    monkeypatch.setattr(
        services.listing_services, "check_boostable", pause_after_the_commune_was_read
    )
    creator, created_orders = in_thread(lambda: order_for(listing, zone))
    deactivator, outcome = in_thread(
        lambda: write_services.update("commune", zone.code, is_active=False)
    )

    creator.start()
    assert reached.wait(timeout=20)
    deactivator.start()
    deactivator.join(timeout=1.5)
    waited = deactivator.is_alive()
    release.set()
    creator.join(timeout=20)
    deactivator.join(timeout=20)

    assert waited, "la désactivation doit attendre la commande en cours de création"
    assert isinstance(created_orders[0], PaymentOrder)
    assert getattr(outcome[0], "code", None) == "commune_has_boosts"
    assert Commune.objects.get(pk=zone.pk).is_active


@pytest.mark.django_db(transaction=True)
def test_an_order_waits_for_a_deactivation_in_progress_then_is_refused(monkeypatch):
    listing = published_listing()
    zone = CommuneFactory()
    first = order_for(published_listing(), CommuneFactory())  # tarif en place
    PaymentOrder.objects.filter(pk=first.pk).delete()
    reached, release = threading.Event(), threading.Event()

    def pause_before_commit(commune):
        reached.set()
        release.wait(timeout=20)

    guards = write_services.deactivation_guards("commune")
    monkeypatch.setitem(
        write_services._DEACTIVATION_GUARDS, "commune", [*guards, pause_before_commit]
    )
    deactivator, _ = in_thread(lambda: write_services.update("commune", zone.code, is_active=False))
    creator, outcome = in_thread(lambda: order_for(listing, zone))

    deactivator.start()
    assert reached.wait(timeout=20)
    creator.start()
    creator.join(timeout=1.5)
    waited = creator.is_alive()
    release.set()
    deactivator.join(timeout=20)
    creator.join(timeout=20)

    assert waited, "la commande doit attendre la fin de la désactivation"
    assert isinstance(outcome[0], InvalidOrderError)
    assert outcome[0].details == {"commune": ["Commune inconnue."]}
    assert not PaymentOrder.objects.filter(commune=zone).exists()


@pytest.mark.django_db(transaction=True)
def test_a_boost_activation_and_a_deactivation_do_not_deadlock(monkeypatch):
    """L'activation tient commande, commune (partagée) et annonce : la désactivation attend la
    commune, sans jamais attendre la commande ni l'annonce, donc sans cycle."""
    zone = CommuneFactory()
    order = waiting(zone)
    reached, release = threading.Event(), threading.Event()
    real_start = boost_services.start_boost

    def start_then_hold(*args, **kwargs):
        attempt = real_start(*args, **kwargs)
        reached.set()
        release.wait(timeout=20)
        return attempt

    monkeypatch.setattr(boost_services, "start_boost", start_then_hold)
    activator, activated = in_thread(lambda: boosts.activate_boost(order.pk))
    deactivator, outcome = in_thread(
        lambda: write_services.update("commune", zone.code, is_active=False)
    )

    activator.start()
    assert reached.wait(timeout=20)
    deactivator.start()
    deactivator.join(timeout=1.5)
    waited = deactivator.is_alive()
    release.set()
    activator.join(timeout=20)
    deactivator.join(timeout=20)

    assert waited
    assert activated == [None]  # aucune erreur d'interblocage
    assert getattr(outcome[0], "code", None) == "commune_has_boosts"
    assert reload_boost_commune(order) == zone.pk


def reload_boost_commune(order) -> int | None:
    return reload(Listing.objects.get(pk=order.target_id)).boost_commune_id
