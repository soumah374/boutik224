"""BE-024-a : désactiver un compte masque sa vitrine et ses annonces, le réactiver les réaffiche."""

from datetime import timedelta

import pytest
from django.contrib.gis.geos import Point
from django.db import connection
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.factories import ProUserFactory
from apps.core.exceptions import DomainError
from apps.listings import lifecycle_services, listing_selectors, listing_services
from apps.listings.models import Listing
from apps.listings.tests.factories import ListingFactory
from apps.listings.tests.helpers import client_for
from apps.loyalty.tests.factories import ProgramVersionFactory
from apps.shops import qr
from apps.shops import services as shop_services
from apps.shops.errors import InvalidQrTokenError
from apps.shops.models import Shop
from apps.shops.tests.factories import ActiveShopFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def shop():
    shop = ActiveShopFactory(name="Atelier Kaloum", location=Point(-13.7, 9.5, srid=4326))
    ProgramVersionFactory(program__shop=shop)
    return shop


@pytest.fixture
def listing(shop):
    return listing_services.publish_listing(
        shop.owner, ListingFactory(shop=shop, title="Boubou brodé").pk
    )


def set_active(shop, active: bool) -> None:
    User.objects.filter(pk=shop.owner_id).update(is_active=active)


def reads(shop, listing) -> dict[str, bool]:
    """Ce qu'un visiteur trouve, partout où la vitrine ou l'annonce est publiée."""
    client = client_for(None)
    base = f"/api/v1/shops/{shop.pk}/"

    def found(url):
        return client.get(url).status_code == 200

    def results(query):
        response = client.get("/api/v1/search/", query)
        assert response.status_code == 200, response.json()
        return bool(response.json()["results"])

    token = qr.make_token(shop.pk, shop.qr_version)
    try:
        shop_services.verify_qr_token(token)
        scanned = True
    except InvalidQrTokenError:
        scanned = False
    return {
        "shop": found(base),
        "listings": found(f"{base}listings/"),
        "gallery": found(f"{base}realizations/"),
        "loyalty": found(f"{base}loyalty-program/"),
        "listing": found(f"/api/v1/listings/{listing.pk}/"),
        "search_title": results({"q": "boubou"}),
        "search_shop": results({"q": "kaloum"}),
        "search_near": results({"lat": 9.5, "lng": -13.7, "radius_km": 5}),
        "short_link": shop_services.resolve_short_code(shop.short_code) is not None,
        "qr": scanned,
    }


def test_disabling_the_account_hides_everything_and_enabling_it_shows_it_again(shop, listing):
    assert set(reads(shop, listing).values()) == {True}

    set_active(shop, False)
    assert set(reads(shop, listing).values()) == {False}, reads(shop, listing)
    shop.refresh_from_db()
    listing.refresh_from_db()
    assert (shop.status, listing.status) == ("active", "published")  # rien à restaurer

    set_active(shop, True)
    assert set(reads(shop, listing).values()) == {True}


def test_a_third_party_learns_nothing_about_a_hidden_shop(shop, listing):
    set_active(shop, False)
    client = client_for(ProUserFactory())
    program = {"kind": "stamps", "goal": 10, "reward": "Une coupe offerte"}

    codes = {
        client.patch(f"/api/v1/shops/{shop.pk}/", {"name": "X"}, format="json").status_code,
        client.patch(f"/api/v1/listings/{listing.pk}/", {"price": 1}, format="json").status_code,
        client.get(f"/api/v1/shops/{shop.pk}/transactions/").status_code,
        client.post(
            f"/api/v1/shops/{shop.pk}/transactions/", {"phone": "622000000"}, format="json"
        ).status_code,
        client.post(
            f"/api/v1/shops/{shop.pk}/loyalty-program/", program, format="json"
        ).status_code,
    }

    assert codes == {404}


def test_a_hidden_listing_cannot_be_boosted(shop, listing):
    set_active(shop, False)

    with pytest.raises(DomainError) as refused:
        listing_services.check_boostable(shop.owner_id, listing.pk)

    assert refused.value.code == "listing_not_boostable"


def test_the_expiry_delay_is_frozen_while_disabled(shop, listing, settings):
    Listing.objects.filter(pk=listing.pk).update(
        refreshed_at=timezone.now() - timedelta(days=settings.LISTING_EXPIRY_DAYS + 1)
    )
    set_active(shop, False)
    lifecycle_services.apply_lifecycle()
    listing.refresh_from_db()
    assert listing.status == "published"

    set_active(shop, True)
    lifecycle_services.apply_lifecycle()
    listing.refresh_from_db()
    assert listing.status == "expired"


def test_reads_do_not_add_one_query_per_listing(shop, listing, django_assert_max_num_queries):
    client = client_for(None)
    url = f"/api/v1/shops/{shop.pk}/listings/"
    for index in range(5):
        extra = ListingFactory(shop=shop, title=f"Annonce {index}")
        listing_services.publish_listing(shop.owner, extra.pk)

    with django_assert_max_num_queries(5):
        assert len(client.get(url).json()["results"]) == 6


def test_the_shop_reference_tells_whether_it_is_public(shop):
    assert shop_services.shop_ref(shop.pk).is_public
    Shop.objects.filter(pk=shop.pk).update(status="suspended")
    assert not shop_services.shop_ref(shop.pk).is_public
    Shop.objects.filter(pk=shop.pk).update(status="active")
    set_active(shop, False)
    assert not shop_services.shop_ref(shop.pk).is_public


def test_no_expiry_date_is_announced_while_disabled(shop, listing):
    def dates():
        found = listing_selectors.get_listing(listing.pk)
        return lifecycle_services.lifecycle_dates(found)

    assert dates()[0] is not None
    set_active(shop, False)
    assert dates() == (None, None)


def test_public_pages_do_not_read_the_number_of_the_owner(shop, listing):
    """Rien à déchiffrer pour un visiteur, et un numéro illisible ne casse pas les pages."""
    with connection.cursor() as cursor:
        cursor.execute(
            "UPDATE accounts_user SET phone = 'illisible' WHERE id = %s", [shop.owner_id]
        )

    assert set(reads(shop, listing).values()) == {True}
