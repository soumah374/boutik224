"""Jeu de données des tests de recherche : annonces publiées par la machine d'états."""

from datetime import timedelta
from typing import Any

from django.contrib.gis.geos import Point
from django.utils import timezone

from apps.listings.models import Actor, Listing
from apps.listings.tests.factories import ListingFactory
from apps.referentials.tests.factories import CommuneFactory, QuartierFactory
from apps.shops.tests.factories import ActiveShopFactory

URL = "/api/v1/search/"
# Kaloum ; 0,001 degré de latitude = environ 111 m.
LAT, LNG = 9.5, -13.7


def point(north: float = 0.0) -> Point:
    return Point(LNG, LAT + north, srid=4326)


def commune(code: str, north: float = 0.0):
    return CommuneFactory(code=code, name=code.title(), centroid=point(north))


def quartier(of, north: float | None = 0.0):
    return QuartierFactory(commune=of, centroid=None if north is None else point(north))


def shop(*, north: float | None = None, quartier=None, rating=None, **fields: Any):
    """Vitrine active ; `north` place sa position exacte (en degrés au nord de l'origine)."""
    if quartier is not None:
        fields["quartier"] = quartier
    if north is not None:
        fields["location"] = point(north)
    if rating is not None:
        fields["rating_average"], fields["rating_count"] = rating
    return ActiveShopFactory(**fields)


def publish(*, age_days: int = 0, boosted_in=None, boost_days: int = 7, **fields: Any) -> Listing:
    listing: Listing = ListingFactory(**fields)  # type: ignore[assignment]
    listing.transition_to(Listing.Status.PROCESSING, Actor.OWNER)
    listing.transition_to(Listing.Status.PUBLISHED, Actor.SYSTEM)
    changes: dict[str, Any] = {}
    if age_days:
        changes["published_at"] = timezone.now() - timedelta(days=age_days)
    if boosted_in is not None:
        changes["boost_commune"] = boosted_in
        changes["boosted_until"] = timezone.now() + timedelta(days=boost_days)
    if changes:
        Listing.objects.filter(pk=listing.pk).update(**changes)
    return listing


def search(client, **params: Any):
    return client.get(URL, params)


def ids(client, **params: Any) -> list[int]:
    response = search(client, **params)
    assert response.status_code == 200, response.content
    return [item["id"] for item in response.json()["results"]]
