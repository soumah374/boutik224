"""Liste « à rembourser » et remboursement constaté par l'équipe, dans l'admin (BE-048)."""

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Permission
from django.test import Client
from django.urls import reverse

from apps.accounts.tests.factories import ModeratorFactory, UserFactory
from apps.listings import listing_services
from apps.payments import boosts
from apps.payments.errors import RefundForbiddenError, RefundNotDueError
from apps.referentials.tests.factories import CommuneFactory

from .boost_helpers import boosted, confirm, deliver_paid, order_for, reload, reload_order, sweep
from .helpers import published_listing

pytestmark = pytest.mark.django_db

CHANGELIST = "admin:payments_paymentorder_changelist"


@pytest.fixture
def due():
    """Commande à rembourser : annonce supprimée avant le démarrage."""
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    confirm(order)
    listing_services.delete_listing(listing.shop.owner, listing.pk)
    deliver_paid(order)
    return reload_order(order)


@pytest.fixture
def admin_user():
    return UserFactory(role="admin", is_staff=True, is_superuser=True)


def logged_in(user) -> Client:
    client = Client()
    client.force_login(user)
    return client


def mark(client, order):
    data = {"action": "mark_refunded", "_selected_action": [order.pk]}
    return client.post(reverse(CHANGELIST), data, follow=True)


def test_the_team_sees_the_orders_to_refund(admin_user, due):
    _, other = boosted()

    response = logged_in(admin_user).get(reverse(CHANGELIST), {"refund": "due"})

    assert response.status_code == 200
    assert [order.pk for order in response.context["cl"].result_list] == [due.pk]
    assert other.pk != due.pk


def test_marking_an_order_refunded_keeps_its_author(admin_user, due):
    response = mark(logged_in(admin_user), due)

    assert response.status_code == 200
    assert reload_order(due).status == "refunded"
    entry = LogEntry.objects.get()
    assert (entry.object_id, entry.user_id) == (str(due.pk), admin_user.pk)
    assert "rembours" in entry.change_message.lower()


def test_an_order_that_is_not_due_is_never_marked_refunded(admin_user):
    _, order = boosted()

    response = mark(logged_in(admin_user), order)

    assert reload_order(order).status == "service_activated"
    assert RefundNotDueError.message in response.content.decode().replace("&#x27;", "'")
    assert not LogEntry.objects.exists()


def test_marking_twice_is_without_effect(admin_user, due):
    boosts.mark_refunded(admin_user, due.pk)

    assert boosts.mark_refunded(admin_user, due.pk).status == "refunded"


@pytest.mark.parametrize("codenames", [["view_paymentorder"], ["change_paymentorder"]])
def test_only_an_administrator_marks_a_refund(due, codenames):
    moderator = ModeratorFactory(is_staff=True)
    moderator.user_permissions.set(Permission.objects.filter(codename__in=codenames))

    mark(logged_in(moderator), due)

    assert reload_order(due).status == "paid"
    with pytest.raises(RefundForbiddenError):
        boosts.mark_refunded(moderator, due.pk)


def test_orders_are_neither_added_edited_nor_deleted(admin_user, due):
    client = logged_in(admin_user)
    change = reverse("admin:payments_paymentorder_change", args=[due.pk])

    assert client.get(reverse("admin:payments_paymentorder_add")).status_code == 403
    client.post(change, {"status": "completed"})
    client.post(reverse("admin:payments_paymentorder_delete", args=[due.pk]), {"post": "yes"})

    assert reload_order(due).status == "paid"
    page = client.get(change).content.decode()
    assert str(due.buyer.phone) not in page


def test_a_waiting_order_is_not_refundable_and_still_starts(admin_user):
    listing = published_listing()
    order = order_for(listing, CommuneFactory())
    confirm(order)
    listing_services.suspend_listing(listing.pk)
    deliver_paid(order)
    assert reload_order(order).refund_due_at is None

    with pytest.raises(RefundNotDueError):
        boosts.mark_refunded(admin_user, order.pk)

    listing_services.reinstate_listing(listing.pk)
    sweep()
    assert reload_order(order).status == "service_activated"
    assert reload(listing).status == "boosted"


def test_a_disabled_administrator_marks_nothing(due):
    disabled = UserFactory(role="admin", is_staff=True, is_superuser=True, is_active=False)

    with pytest.raises(RefundForbiddenError):
        boosts.mark_refunded(disabled, due.pk)

    assert reload_order(due).status == "paid"


def test_an_administrator_without_the_change_permission_marks_nothing(due):
    """Le rôle suffit au service : c'est l'action de l'admin qui exige le droit de modification."""
    viewer = UserFactory(role="admin", is_staff=True)
    viewer.user_permissions.set(Permission.objects.filter(codename="view_paymentorder"))

    response = mark(logged_in(viewer), due)

    assert response.status_code == 200
    assert reload_order(due).status == "paid"
    assert not LogEntry.objects.exists()
