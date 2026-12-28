"""Migration 0005 (BE-025) : les annonces déjà là gardent leur ancienneté."""

from datetime import UTC, datetime

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

pytestmark = pytest.mark.django_db(transaction=True)

BEFORE = [("listings", "0004_listing")]
AFTER = [("listings", "0005_listing_lifecycle")]


def migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    executor.loader.build_graph()
    return executor.loader.project_state(targets).apps


@pytest.fixture
def restore():
    yield
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())


def test_existing_listings_keep_their_age_and_the_migration_reverses(restore):
    from apps.shops.tests.factories import ActiveShopFactory

    shop = ActiveShopFactory()
    old = migrate(BEFORE).get_model("listings", "Listing")
    written = datetime(2025, 3, 1, 10, 0, tzinfo=UTC)
    listing = old.objects.create(shop_id=shop.pk, kind="service", title="Couture")
    old.objects.filter(pk=listing.pk).update(updated_at=written)

    new = migrate(AFTER).get_model("listings", "Listing")

    assert new.objects.get(pk=listing.pk).refreshed_at == written
    migrate(BEFORE)


@pytest.mark.django_db
def test_the_previous_release_can_still_create_listings():
    """INSERT sans la nouvelle colonne, comme le ferait le code encore en service."""
    from apps.listings.models import Listing
    from apps.listings.tests.factories import ListingFactory

    listing = ListingFactory()
    known = [
        field.column
        for field in Listing._meta.concrete_fields
        if field.column not in {"id", "refreshed_at"} and not field.generated
    ]
    columns = ", ".join(connection.ops.quote_name(column) for column in known)
    with connection.cursor() as cursor:
        cursor.execute(
            f"INSERT INTO listings_listing ({columns}) "  # noqa: S608
            f"SELECT {columns} FROM listings_listing WHERE id = %s RETURNING id",
            [listing.pk],
        )
        created = cursor.fetchone()[0]

    assert Listing.objects.get(pk=created).refreshed_at is not None
