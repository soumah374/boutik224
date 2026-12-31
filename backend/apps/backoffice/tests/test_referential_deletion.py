"""Suppression d'un référentiel (BE-062) : refusée dès qu'il est utilisé."""

import threading

import pytest
from django.db import IntegrityError, connection
from django.utils import timezone

from apps.listings.tests.factories import ListingFactory
from apps.payments.tests.factories import PaymentOrderFactory, TariffFactory
from apps.referentials import selectors as referential_selectors
from apps.referentials.models import Trade
from apps.referentials.tests.factories import (
    CategoryFactory,
    CommuneFactory,
    QuartierFactory,
    TradeFactory,
)
from apps.shops.tests.factories import ShopFactory

from .referential_helpers import delete, model, staff, trace

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin():
    return staff()


def refused(admin, kind, item, usage):
    count = model(kind).objects.count()

    response = delete(admin, kind, item.code)

    assert response.status_code == 409, response.content
    assert response.json()["code"] == "referential_in_use"
    assert response.json()["details"] == {"usage": usage}
    assert model(kind).objects.count() == count
    assert trace() == []


def test_a_trade_held_by_shops_keeps_its_links(admin):
    trade = TradeFactory()
    shops = [ShopFactory(trades=[trade]), ShopFactory(trades=[trade])]

    refused(admin, "trade", trade, {"shops": 2})

    assert all(list(shop.trades.all()) == [trade] for shop in shops)


def test_a_quartier_holding_a_shop(admin):
    quartier = QuartierFactory()
    ShopFactory(quartier=quartier)

    refused(admin, "quartier", quartier, {"shops": 1})


def test_a_category_holding_listings_even_deleted_ones(admin):
    category = CategoryFactory()
    ListingFactory(category=category, deleted_at=timezone.now())

    refused(admin, "category", category, {"listings": 1})


def test_a_category_with_subcategories(admin):
    root = CategoryFactory()
    CategoryFactory(parent=root)

    refused(admin, "category", root, {"subcategories": 1})


def test_a_commune_with_quartiers(admin):
    quartier = QuartierFactory()

    refused(admin, "commune", quartier.commune, {"quartiers": 1})


def test_a_commune_priced_ordered_and_boosted(admin):
    commune = CommuneFactory()
    TariffFactory(commune=commune)
    PaymentOrderFactory(commune=commune)
    ListingFactory(boost_commune=commune, boosted_until=timezone.now())

    refused(admin, "commune", commune, {"tariffs": 1, "payment_orders": 1, "listings": 1})


def test_every_reference_to_a_referential_is_known():
    """Une nouvelle relation vers un référentiel est comptée d'office ; ce test oblige à la
    nommer et à la tester."""
    found = {
        (kind, relation.related_model._meta.label_lower, relation.field.name)
        for kind, referential in referential_selectors.MODELS.items()
        for relation in referential._meta.related_objects
    }

    assert found == {
        ("commune", "referentials.quartier", "commune"),
        ("commune", "listings.listing", "boost_commune"),
        ("commune", "payments.tariff", "commune"),
        ("commune", "payments.paymentorder", "commune"),
        ("quartier", "shops.shop", "quartier"),
        ("category", "referentials.category", "parent"),
        ("category", "listings.listing", "category"),
        ("trade", "shops.shop", "trades"),
    }


@pytest.mark.django_db(transaction=True)
def test_a_shop_taking_the_trade_during_its_deletion_is_not_silently_unlinked(monkeypatch):
    """Le métier est verrouillé avant le comptage : un lien posé entre le comptage et la
    suppression attend, puis échoue, au lieu d'être effacé sans rien dire."""
    admin, trade, shop = staff(), TradeFactory(), ShopFactory()
    real_usage = referential_selectors.usage
    errors: list[Exception] = []
    finished_before_deletion: list[bool] = []

    def take_the_trade() -> None:
        try:
            shop.trades.add(Trade.objects.get(pk=trade.pk))
        except (IntegrityError, Trade.DoesNotExist) as exc:
            errors.append(exc)
        finally:
            connection.close()

    other = threading.Thread(target=take_the_trade)

    def usage_then_concurrent_link(item):
        found = real_usage(item)
        other.start()
        other.join(timeout=1.5)
        finished_before_deletion.append(not other.is_alive())
        return found

    monkeypatch.setattr(referential_selectors, "usage", usage_then_concurrent_link)

    response = delete(admin, "trade", trade.code)
    other.join(timeout=10)

    assert response.status_code == 204, response.content
    assert finished_before_deletion == [False]
    assert [type(error) for error in errors] == [IntegrityError]
    assert not Trade.objects.filter(pk=trade.pk).exists()
