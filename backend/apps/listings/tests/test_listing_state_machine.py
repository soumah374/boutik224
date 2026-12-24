"""Table des transitions d'une annonce (BE-024) : qui peut faire quoi, et contraintes de base."""

import itertools
import uuid
from typing import cast

import pytest
from django.db import IntegrityError, transaction

from apps.listings.errors import InvalidListingTransitionError
from apps.listings.models import Listing, ListingPhoto

from .factories import ListingFactory

pytestmark = pytest.mark.django_db

STATES = ("draft", "processing", "published", "boosted", "suspended", "sold", "expired", "archived")
ACTORS = ("owner", "staff", "system")

# (origine, cible) -> acteurs autorisés. Tout le reste est refusé.
ALLOWED = {
    ("draft", "processing"): {"owner"},
    ("draft", "archived"): {"owner", "system"},
    ("processing", "published"): {"system"},
    ("processing", "draft"): {"owner", "system"},
    ("processing", "archived"): {"owner", "system"},
    ("published", "boosted"): {"system"},
    ("published", "suspended"): {"staff"},
    ("published", "sold"): {"owner"},
    ("published", "expired"): {"system"},
    ("published", "archived"): {"owner", "system"},
    ("boosted", "published"): {"system"},
    ("boosted", "suspended"): {"staff"},
    ("boosted", "sold"): {"owner"},
    ("boosted", "expired"): {"system"},
    ("boosted", "archived"): {"owner", "system"},
    ("suspended", "published"): {"staff"},
    ("suspended", "archived"): {"owner", "system"},
    ("sold", "processing"): {"owner"},
    ("sold", "archived"): {"owner", "system"},
    ("expired", "processing"): {"owner"},
    ("expired", "archived"): {"owner", "system"},
}


def in_state(state: str) -> Listing:
    listing = cast(Listing, ListingFactory())
    Listing.objects.filter(pk=listing.pk).update(status=state)  # arrangement de test seulement
    listing.refresh_from_db()
    return listing


def test_the_states_are_those_of_the_diagram():
    assert tuple(Listing.Status.values) == STATES


@pytest.mark.parametrize(
    ("source", "target", "actor"), list(itertools.product(STATES, STATES, ACTORS))
)
def test_only_the_listed_transitions_are_allowed(source, target, actor):
    listing = in_state(source)
    if actor in ALLOWED.get((source, target), set()):
        listing.transition_to(target, actor)
        listing.refresh_from_db()
        assert listing.status == target
    else:
        with pytest.raises(InvalidListingTransitionError) as error:
            listing.transition_to(target, actor)
        assert error.value.details == {"from": source, "to": target}
        listing.refresh_from_db()
        assert listing.status == source


def test_a_transition_records_its_dates():
    listing = in_state("processing")
    before = listing.status_changed_at
    listing.transition_to("published", "system")
    assert listing.published_at == listing.status_changed_at > before


def refused(**values):
    with pytest.raises(IntegrityError), transaction.atomic():
        ListingFactory(**values)


@pytest.mark.parametrize(
    "values",
    [
        {"price": -1},
        {"price": 0},
        {"price": 10_000_000_001},
        {"price": None, "kind": "product"},
        {"kind": "service", "stock": 1},
    ],
)
def test_the_database_refuses_incoherent_values(values):
    refused(**values)


def test_the_database_keeps_at_most_five_ordered_photos():
    listing = ListingFactory()
    for position in range(5):
        ListingPhoto.objects.create(listing=listing, media_id=uuid.uuid4(), position=position)
    with pytest.raises(IntegrityError), transaction.atomic():
        ListingPhoto.objects.create(listing=listing, media_id=uuid.uuid4(), position=5)


@pytest.mark.parametrize("duplicate", ["position", "media_id"])
def test_the_database_refuses_duplicate_rank_or_media(duplicate):
    listing = ListingFactory()
    first = ListingPhoto.objects.create(listing=listing, media_id=uuid.uuid4(), position=0)
    values = {"media_id": uuid.uuid4(), "position": 1, duplicate: getattr(first, duplicate)}
    with pytest.raises(IntegrityError), transaction.atomic():
        ListingPhoto.objects.create(listing=listing, **values)
