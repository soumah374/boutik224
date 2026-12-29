"""BE-030 : colonnes d'interface (note, boost) et leurs contraintes."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.listings.models import Listing
from apps.shops.models import Shop
from apps.shops.tests.factories import ShopFactory

from .helpers import commune, publish

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("average", "count"),
    [(None, 1), (Decimal("4.00"), 0), (Decimal("5.01"), 1), (Decimal("0.50"), 1)],
)
def test_rating_columns_stay_consistent(average, count):
    current = ShopFactory()

    with pytest.raises(IntegrityError), transaction.atomic():
        Shop.objects.filter(pk=current.pk).update(rating_average=average, rating_count=count)


@pytest.mark.parametrize("field", ["boosted_until", "boost_commune"])
def test_boost_needs_both_a_date_and_a_zone(field):
    listing = publish()
    value = commune("kaloum") if field == "boost_commune" else timezone.now() + timedelta(1)

    with pytest.raises(IntegrityError), transaction.atomic():
        Listing.objects.filter(pk=listing.pk).update(**{field: value})


def test_columns_unknown_to_the_previous_version_have_a_database_default():
    """Déploiement progressif : la version précédente insère sans ces colonnes."""
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT column_name, column_default, is_nullable, is_generated "
            "FROM information_schema.columns WHERE (table_name, column_name) IN "
            "(('shops_shop','rating_average'), ('shops_shop','rating_count'), "
            "('shops_shop','search_vector'), ('listings_listing','boosted_until'), "
            "('listings_listing','boost_commune_id'), ('listings_listing','search_vector'))"
        )
        rows = cursor.fetchall()

    assert len(rows) == 6
    for name, default, nullable, generated in rows:
        assert default is not None or nullable == "YES" or generated == "ALWAYS", name


@pytest.mark.parametrize("app", ["listings 0006", "shops 0005"])
def test_table_rewrites_do_not_queue_behind_a_long_query(app):
    """La réécriture bloque lectures et écritures : mieux vaut échouer et rejouer qu'attendre
    le verrou derrière une requête longue, toutes les suivantes en file."""
    out = StringIO()
    call_command("sqlmigrate", *app.split(), stdout=out)

    assert "SET LOCAL lock_timeout" in out.getvalue()
