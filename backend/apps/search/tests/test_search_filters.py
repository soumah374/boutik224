"""BE-030 : filtres de GET /api/v1/search/ (F-30, F-31)."""

import pytest

from apps.listings import listing_services
from apps.listings.models import Actor, Listing
from apps.listings.tests.factories import ListingFactory
from apps.referentials.tests.factories import CategoryFactory, TradeFactory
from apps.shops import services as shop_services

from .helpers import LAT, LNG, commune, ids, publish, quartier, search, shop

pytestmark = pytest.mark.django_db


def test_anonymous_search_returns_a_compact_public_card(api_client):
    place = commune("kaloum")
    listing = publish(title="Robe en bazin", shop=shop(quartier=quartier(place)))

    response = search(api_client)

    assert response.status_code == 200
    body = response.json()
    assert body["next"] is None
    (item,) = body["results"]
    assert item["id"] == listing.pk
    assert item["title"] == "Robe en bazin"
    assert item["price"] == 150_000
    assert item["kind"] == "product"
    assert item["category"]["code"] == listing.category.code
    assert item["shop"]["id"] == listing.shop_id
    assert item["shop"]["commune"]["code"] == "kaloum"
    assert item["shop"]["rating_average"] is None
    assert item["shop"]["rating_count"] == 0
    assert item["distance_m"] is None
    assert item["is_boosted"] is False
    assert item["images"] == {}
    assert set(item) == {
        "id",
        "kind",
        "title",
        "price",
        "category",
        "shop",
        "images",
        "published_at",
        "distance_m",
        "is_boosted",
    }


def test_only_public_listings_are_returned(api_client):
    visible = publish()
    ListingFactory()  # brouillon
    sold = publish()
    sold.transition_to(Listing.Status.SOLD, Actor.OWNER)
    suspended = publish()
    suspended.transition_to(Listing.Status.SUSPENDED, Actor.STAFF)
    boosted = publish()
    boosted.transition_to(Listing.Status.BOOSTED, Actor.SYSTEM)
    hidden = publish()
    shop_services.suspend_shop(hidden.shop_id)
    erased = publish()
    Listing.erase_many([erased.pk], Actor.OWNER)

    assert set(ids(api_client)) == {visible.pk, boosted.pk}


def test_search_uses_the_same_public_definition_as_the_listings_module(api_client):
    publish()
    sold = publish()
    sold.transition_to(Listing.Status.SOLD, Actor.OWNER)
    ListingFactory()

    public = set(listing_services.public_listings().values_list("pk", flat=True))

    assert set(ids(api_client)) == public


@pytest.mark.parametrize(
    ("stored", "query"),
    [
        ("Électricien à domicile", "electricien"),
        ("electricien a domicile", "Électricien"),
        ("Électricienne agréée", "électricien"),
        ("Robes de cérémonie", "robe ceremonie"),
    ],
)
def test_text_search_ignores_accents_case_and_plural(api_client, stored, query):
    found = publish(title=stored)
    publish(title="Sac en cuir")

    assert ids(api_client, q=query) == [found.pk]


def test_text_search_covers_description_shop_name_trade_and_category(api_client):
    by_description = publish(title="Offre", description="Tissu indigo")
    by_shop = publish(title="Offre", shop=shop(name="Indigo Créations"))
    by_trade = publish(title="Offre", shop=shop(trades=[TradeFactory(name="Teinture indigo")]))
    by_category = publish(title="Offre", category=CategoryFactory(name="Pagnes indigo"))
    root = CategoryFactory(name="Indigo")
    by_root = publish(title="Offre", category=CategoryFactory(name="Draps", parent=root))
    publish(title="Offre")

    found = ids(api_client, q="indigo")

    assert set(found) == {by_description.pk, by_shop.pk, by_trade.pk, by_category.pk, by_root.pk}


def test_every_word_must_match_but_in_any_field(api_client):
    found = publish(title="Robe brodée", shop=shop(name="Atelier Mariama"))
    publish(title="Robe brodée", shop=shop(name="Chez Fatou"))
    publish(title="Sac", shop=shop(name="Atelier Mariama"))

    assert ids(api_client, q="robe mariama") == [found.pk]


def test_stopwords_do_not_empty_the_results(api_client):
    found = publish(title="Sac en cuir")

    assert ids(api_client, q="le sac de cuir") == [found.pk]


@pytest.mark.parametrize("query", ["de la", "!!!", "&|!():*", "' OR 1=1 --"])
def test_query_without_a_usable_word_finds_nothing(api_client, query):
    publish(title="Sac en cuir")

    assert ids(api_client, q=query) == []


def test_blank_query_is_ignored(api_client):
    found = publish()

    assert ids(api_client, q="   ") == [found.pk]


def test_suspended_shop_is_not_found_by_its_name(api_client):
    hidden = publish(shop=shop(name="Indigo"))
    shop_services.suspend_shop(hidden.shop_id)

    assert ids(api_client, q="indigo") == []


def test_category_filter_includes_subcategories_of_a_root(api_client):
    root = CategoryFactory(code="mode")
    child = CategoryFactory(code="robes", parent=root)
    in_root = publish(category=root)
    in_child = publish(category=child)
    publish()

    assert set(ids(api_client, category="mode")) == {in_root.pk, in_child.pk}
    assert ids(api_client, category="robes") == [in_child.pk]


def test_trade_commune_and_kind_filters(api_client):
    kaloum, ratoma = commune("kaloum"), commune("ratoma", north=0.1)
    trade = TradeFactory(code="couture")
    sewing = publish(shop=shop(quartier=quartier(kaloum), trades=[trade]))
    far = publish(shop=shop(quartier=quartier(ratoma)))
    service = publish(
        kind="service", price=None, category=None, shop=shop(quartier=quartier(ratoma))
    )

    assert ids(api_client, trade="couture") == [sewing.pk]
    assert set(ids(api_client, commune="ratoma")) == {far.pk, service.pk}
    assert ids(api_client, kind="service") == [service.pk]
    assert ids(api_client, commune="ratoma", kind="product") == [far.pk]


def test_radius_uses_the_shop_location_then_the_quartier_centroid(api_client):
    place = commune("kaloum")
    near = publish(shop=shop(north=0.005, quartier=quartier(place, north=1.0)))  # 550 m
    by_quartier = publish(shop=shop(quartier=quartier(place, north=0.01)))  # 1,1 km
    publish(shop=shop(north=0.05, quartier=quartier(place, north=0.0)))  # 5,5 km
    publish(shop=shop(quartier=quartier(place, north=None)))  # position inconnue

    assert set(ids(api_client, lat=LAT, lng=LNG, radius_km=2)) == {near.pk, by_quartier.pk}


@pytest.mark.parametrize(
    ("param", "value"),
    [("category", "inconnue"), ("trade", "inconnu"), ("commune", "inconnue")],
)
def test_unknown_referential_code_is_rejected(api_client, param, value):
    response = search(api_client, **{param: value})

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert param in response.json()["details"]
