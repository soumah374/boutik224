"""BE-021-d : une photo qui ne sert plus est supprimée du stockage 7 jours après son retrait ;
une photo utilisée, ou réutilisée entre-temps, ne l'est jamais."""

import logging
import threading
from datetime import UTC, datetime, timedelta

import pytest
from django.apps import apps as django_apps
from django.db import connection, models, transaction
from freezegun import freeze_time

from apps.accounts.services import anonymize_account
from apps.listings import cleanup_services, listing_services, services
from apps.listings.models import Media
from apps.listings.tasks import cleanup_unused_media
from apps.shops import services as shop_services
from apps.shops.errors import MediaUnknownError
from apps.shops.models import ShopRealization
from apps.shops.tests.factories import ActiveShopFactory

from .factories import ListingFactory, ReadyMediaFactory
from .helpers import client_for, media_url
from .test_purge_isolation import StorageProbe, keys_of, listed, media_with_objects

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

START = datetime(2026, 3, 1, 12, 0, tzinfo=UTC)


def at(**delta):
    return freeze_time(START + timedelta(**delta))


def run(**delta) -> None:
    with at(**delta):
        cleanup_unused_media()


def purged(media: Media) -> bool:
    media.refresh_from_db()
    gone = not keys_of(media) & listed()
    assert gone == (media.status == "deleted" and media.purged_at is not None)
    return gone


@pytest.fixture
def shop():
    return ActiveShopFactory()


@pytest.fixture
def photo(shop):
    with freeze_time(START):
        return media_with_objects(shop.owner, 0)


def add_to_gallery(shop, media) -> ShopRealization:
    return shop_services.add_realization(shop.owner, shop, media.pk)[0]


# --------------------------------------------------------------------- délai de sécurité
def test_the_default_delay_is_seven_days(settings):
    assert settings.MEDIA_UNUSED_RETENTION_DAYS == 7


def test_a_photo_removed_from_the_gallery_is_deleted_after_seven_days(shop, photo):
    item = add_to_gallery(shop, photo)
    run(days=30)
    assert not purged(photo)
    shop_services.remove_realization(shop.owner, shop, item.pk)

    run(days=30, hours=1)  # constat : plus utilisée
    run(days=37)
    assert not purged(photo)
    run(days=37, hours=1)

    assert purged(photo)
    assert client_for(shop.owner).get(media_url(photo.pk)).status_code == 404


@pytest.mark.parametrize("removal", ["photos", "deletion"])
def test_a_photo_removed_from_a_listing_is_deleted_after_seven_days(shop, photo, removal):
    listing = listing_services.create_listing(
        shop.owner, kind="service", title="Coiffure", photos=[photo.pk]
    )
    run(days=30)
    if removal == "photos":
        listing_services.update_listing(shop.owner, listing.pk, photos=[])
    else:
        listing_services.delete_listing(shop.owner, listing.pk)

    run(days=30, hours=1)
    assert not purged(photo)
    run(days=38)

    assert purged(photo)


@pytest.mark.parametrize("status", ["pending", "uploaded", "ready", "failed"])
def test_a_photo_never_used_is_deleted_too(shop, status):
    media = media_with_objects(shop.owner, 0, status)

    run()
    run(days=7)

    assert purged(media)


@pytest.mark.parametrize("state", ["draft", "processing", "suspended", "sold", "archived"])
def test_a_photo_of_a_listing_in_any_state_is_kept(shop, photo, state):
    listing = ListingFactory(shop=shop)
    listing.photos.create(media_id=photo.pk, position=0)
    type(listing).objects.filter(pk=listing.pk).update(status=state)

    run()
    run(days=100)

    assert not purged(photo)


def test_a_photo_used_in_one_place_only_is_kept(shop, photo):
    item = add_to_gallery(shop, photo)
    listing_services.create_listing(shop.owner, kind="service", title="Coiffure", photos=[photo.pk])
    shop_services.remove_realization(shop.owner, shop, item.pk)

    run()
    run(days=100)

    assert not purged(photo)


@pytest.mark.parametrize("place", ["gallery", "listing"])
def test_a_reused_photo_starts_a_new_delay(shop, photo, place):
    """Réutilisée puis retirée entre deux passages : le délai repart du dernier retrait."""
    run()
    if place == "gallery":
        item = add_to_gallery(shop, photo)
        shop_services.remove_realization(shop.owner, shop, item.pk)
    else:
        listing = listing_services.create_listing(
            shop.owner, kind="service", title="Coiffure", photos=[photo.pk]
        )
        listing_services.update_listing(shop.owner, listing.pk, photos=[])

    run(days=8)
    assert not purged(photo)
    run(days=15)
    assert purged(photo)


def test_a_photo_back_in_use_without_the_service_is_kept(shop, photo):
    """Rattachée par un autre chemin : l'usage réel prime sur la date enregistrée."""
    run()
    ShopRealization.objects.create(shop=shop, media_id=photo.pk, position=0)

    run(days=8)

    assert not purged(photo)
    photo.refresh_from_db()
    assert photo.unused_since is None


# ------------------------------------------------------------------------- robustesse
def test_a_storage_failure_is_isolated_counted_and_retried(shop, caplog):
    media = [media_with_objects(shop.owner, 0) for _ in range(3)]
    run()
    with (
        StorageProbe({f"media/{media[0].pk}/"}),
        caplog.at_level(logging.INFO, logger="apps.listings"),
    ):
        run(days=8)

    media[0].refresh_from_db()
    assert (media[0].status, media[0].purged_at) == ("deleted", None)
    assert purged(media[1]) and purged(media[2])
    assert "media_cleanup purged=2 failed=1" in caplog.text
    assert str(media[0].pk) not in caplog.text and "webp" not in caplog.text

    run(days=8, hours=1)
    assert purged(media[0])


def test_failing_media_do_not_starve_the_others(shop, settings):
    """Un lot entier en échec passe derrière les autres à l'exécution suivante."""
    settings.MEDIA_CLEANUP_BATCH_SIZE = 2
    with freeze_time(START):
        media = [media_with_objects(shop.owner, 0) for _ in range(4)]
    run()
    first = list(Media.objects.order_by("updated_at", "pk")[:2])
    with StorageProbe({f"media/{m.pk}/" for m in first}):
        run(days=8)
        run(days=8, hours=1)

    assert Media.objects.filter(purged_at__isnull=False).count() == 2
    assert not Media.objects.filter(pk__in=[m.pk for m in first], purged_at__isnull=False)
    assert len(media) == 4


def test_a_purged_photo_is_not_touched_again(shop, photo):
    run()
    run(days=8)
    with StorageProbe(set()) as probe:
        run(days=9)

    assert probe.prefixes == []


def test_marking_walks_through_every_batch(shop, settings):
    settings.MEDIA_CLEANUP_BATCH_SIZE = 2
    for _ in range(5):
        ReadyMediaFactory(owner=shop.owner)

    run()

    in_use = shop.photos.values_list("media_id", flat=True)  # la photo de la vitrine
    assert not Media.objects.exclude(pk__in=in_use).filter(unused_since__isnull=True).exists()


def test_media_of_a_deleted_account_are_left_to_the_account_purge(shop, photo):
    """La suppression du compte a sa propre purge, immédiate (BE-021-c)."""
    anonymize_account(shop.owner)
    services.purge_user_media(shop.owner_id)
    assert purged(photo)
    with StorageProbe(set()) as probe:
        run()
        run(days=8)

    assert probe.prefixes == []


def test_the_cleanup_is_scheduled(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["listings-media-cleanup"]
    assert entry["task"] == cleanup_unused_media.name


# ------------------------------------------------------------------------ concurrence
def in_thread(work):
    def target():
        try:
            work()
        finally:
            connection.close()

    thread = threading.Thread(target=target)
    thread.start()
    return thread


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("place", ["gallery", "listing"])
def test_a_photo_being_reused_is_not_deleted(place):
    """Le nettoyage attend la réutilisation en cours, puis constate qu'elle sert."""
    shop = ActiveShopFactory()
    photo = media_with_objects(shop.owner, 0)
    run()
    with transaction.atomic():
        if place == "gallery":
            add_to_gallery(shop, photo)
        else:
            listing_services.create_listing(
                shop.owner, kind="service", title="Coiffure", photos=[photo.pk]
            )
        cutoff = START + timedelta(days=8)
        thread = in_thread(lambda: cleanup_services.purge_unused(photo.pk, before=cutoff))
        thread.join(timeout=1)
        assert thread.is_alive()  # il attend le verrou du média
    thread.join(timeout=10)

    assert not purged(photo)


@pytest.mark.django_db(transaction=True)
def test_a_photo_being_deleted_cannot_be_reused():
    shop = ActiveShopFactory()
    photo = media_with_objects(shop.owner, 0)
    errors = []

    def reuse():
        try:
            add_to_gallery(shop, photo)
        except MediaUnknownError:
            errors.append("unknown")

    with transaction.atomic():
        Media.objects.select_for_update().get(pk=photo.pk).transition_to("deleted")
        thread = in_thread(reuse)
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)

    assert errors == ["unknown"]
    assert not ShopRealization.objects.exists()


@pytest.mark.django_db(transaction=True)
def test_the_gallery_and_a_listing_can_take_the_same_photo_together():
    """L'annonce tient la photo puis, au commit, lit la vitrine (clé étrangère) ; la galerie tient
    la vitrine puis attend la photo. Aucune des deux requêtes ne doit être annulée."""
    shop = ActiveShopFactory()
    photo = media_with_objects(shop.owner, 0)
    with transaction.atomic():
        listing_services.create_listing(
            shop.owner, kind="service", title="Coiffure", photos=[photo.pk]
        )
        thread = in_thread(lambda: add_to_gallery(shop, photo))
        thread.join(timeout=1)
        assert thread.is_alive()
    thread.join(timeout=10)

    assert ShopRealization.objects.filter(media_id=photo.pk).exists()


@pytest.mark.django_db(transaction=True)
def test_dating_the_photos_never_waits_for_a_request():
    """Sans attente, pas d'interblocage avec une requête qui tient plusieurs photos."""
    shop = ActiveShopFactory()
    busy, free = (media_with_objects(shop.owner, 0) for _ in range(2))
    with transaction.atomic():
        Media.objects.select_for_update().get(pk=busy.pk)
        thread = in_thread(cleanup_services.refresh_unused_dates)
        thread.join(timeout=10)
        assert not thread.is_alive()
    busy.refresh_from_db()
    free.refresh_from_db()

    assert busy.unused_since is None  # au prochain passage
    assert free.unused_since is not None


# --------------------------------------------------------------------------- garde
def test_the_use_is_checked_again_just_before_deleting(shop, photo):
    """Dernier rempart : échue sur le papier, mais utilisée."""
    run()
    ShopRealization.objects.create(shop=shop, media_id=photo.pk, position=0)

    assert not cleanup_services.purge_unused(photo.pk, before=START + timedelta(days=8))

    assert not purged(photo)
    photo.refresh_from_db()
    assert photo.unused_since is None


def test_the_delay_is_checked_again_just_before_deleting(photo):
    run()
    assert not cleanup_services.purge_unused(photo.pk, before=START - timedelta(seconds=1))
    assert not purged(photo)


def test_a_photo_that_always_fails_lets_the_newer_ones_through(shop, settings):
    settings.MEDIA_CLEANUP_BATCH_SIZE = 1
    with at(days=0):
        broken = media_with_objects(shop.owner, 0)
    with StorageProbe({f"media/{broken.pk}/"}):
        run()
        run(days=8)
        with at(days=8, hours=23):
            newer = media_with_objects(shop.owner, 0)
        run(days=9)
        run(days=16, hours=1)

    assert purged(newer)


def test_a_slow_storage_does_not_hold_the_worker(shop, settings, monkeypatch, caplog):
    """Budget de temps épuisé : le reste attend le passage suivant."""
    photos = [media_with_objects(shop.owner, 0) for _ in range(3)]
    run()
    clock = iter([0, 1, settings.MEDIA_CLEANUP_MAX_SECONDS + 1])
    with at(days=8), caplog.at_level(logging.INFO, logger="apps.listings"):
        # Une fois l'horloge figée : freezegun remplace lui aussi `monotonic`.
        monkeypatch.setattr(cleanup_services, "monotonic", lambda: next(clock))
        cleanup_unused_media()

    assert sum(purged(photo) for photo in photos) == 1
    assert "interrupted=True" in caplog.text


# Champs UUID qui ne désignent pas une photo.
OTHER_UUIDS = {
    ("accounts.Device", "device_id"),
    ("core.FailedEvent", "event_id"),
    ("core.OutboxEvent", "uid"),
    ("core.ProcessedEvent", "event_id"),
    ("listings.Media", "id"),
    ("payments.PaymentOrder", "idempotency_key"),
}
MEDIA_FIELDS = {
    ("listings.ListingPhoto", "media_id"),
    ("shops.ShopPhoto", "media_id"),
    ("shops.ShopRealization", "media_id"),
}


def test_every_field_that_may_designate_a_media_is_known_to_the_cleanup():
    """Un nouveau champ qui désigne une photo va dans `cleanup_services.media_in_use`, sinon ses
    photos seraient supprimées au bout de 7 jours. Un UUID sans rapport va dans `OTHER_UUIDS`."""
    fields = {
        (model._meta.label, field.name)
        for model in django_apps.get_models()
        for field in model._meta.get_fields()
        if getattr(field, "concrete", False)
        and (
            "media" in field.name
            or field.related_model is Media
            or isinstance(field, models.UUIDField)
        )
    }

    assert fields == MEDIA_FIELDS | OTHER_UUIDS
