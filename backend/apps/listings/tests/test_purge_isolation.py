"""BE-021-c : la purge RGPD d'un compte isole chaque média. Un objet non supprimable ne bloque
ni les autres médias, ni leur état ; les médias en échec sont repris, jamais ceux déjà purgés."""

import logging
import uuid
from datetime import timedelta
from unittest import mock

import pytest
from django.utils import timezone

from apps.listings import services, storage
from apps.listings.models import Media, master_key, media_prefix, variant_key
from apps.listings.tasks import purge_user_media
from apps.listings.tests.helpers import make_user

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


def put_all(*keys: str) -> None:
    for key in keys:
        storage.get_storage().put(key, b"x", content_type="image/webp")


def listed() -> set[str]:
    store = storage.get_storage()
    assert isinstance(store, storage.S3ObjectStorage)
    pages = store._client.get_paginator("list_objects_v2").paginate(Bucket=store.bucket)
    return {item["Key"] for page in pages for item in page.get("Contents", [])}


def media_with_objects(owner, age_minutes: int, status: str = "ready") -> Media:
    media = Media.objects.create(
        owner=owner,
        content_type="image/jpeg",
        declared_size=1,
        original_key=f"uploads/{owner.pk}/{uuid.uuid4()}",
        status=status,
        created_at=timezone.now() - timedelta(minutes=age_minutes),
    )
    put_all(variant_key(media.pk, 200), variant_key(media.pk, 400), master_key(media.pk))
    return media


def account_with_three_media() -> tuple[Media, Media, Media]:
    owner = make_user()
    # Le plus ancien est traité en premier : c'est lui qui échoue.
    return tuple(media_with_objects(owner, age) for age in (30, 20, 10))  # type: ignore[return-value]


def keys_of(media: Media) -> set[str]:
    return {variant_key(media.pk, 200), variant_key(media.pk, 400), master_key(media.pk)}


class StorageProbe:
    """Enregistre les préfixes traités ; refuse la suppression de ceux de `blocked`."""

    def __init__(self, blocked: set[str]) -> None:
        self.blocked = blocked
        self.prefixes: list[str] = []
        self._real = storage.S3ObjectStorage.delete_prefix

    def __enter__(self):
        probe = self

        def wrapper(store, prefix):
            probe.prefixes.append(prefix)
            if prefix in probe.blocked:
                raise storage.ObjectDeletionError(((f"{prefix}200.webp", "AccessDenied"),))
            return probe._real(store, prefix)

        self._patch = mock.patch.object(storage.S3ObjectStorage, "delete_prefix", wrapper)
        self._patch.start()
        return self

    def __exit__(self, *exc):
        self._patch.stop()


def test_a_failure_on_the_first_media_does_not_stop_the_following_ones():
    first, second, third = account_with_three_media()
    with StorageProbe({media_prefix(first.pk)}), pytest.raises(storage.ObjectDeletionError):
        services.purge_user_media(first.owner_id)
    left = listed()
    assert not (left & keys_of(second))
    assert not (left & keys_of(third))
    assert {variant_key(first.pk, 200)} <= left  # l'objet bloqué subsiste, identifiable


def test_the_error_reports_the_number_of_media_left_without_any_key():
    first, *_ = account_with_three_media()
    with StorageProbe({media_prefix(first.pk)}), pytest.raises(storage.ObjectDeletionError) as info:
        services.purge_user_media(first.owner_id)
    assert getattr(info.value, "remaining_media", None) == 1
    assert str(first.pk) not in str(info.value)


def test_a_retry_purges_the_failed_media_and_does_not_touch_the_others_again():
    first, second, third = account_with_three_media()
    with StorageProbe({media_prefix(first.pk)}), pytest.raises(storage.ObjectDeletionError):
        services.purge_user_media(first.owner_id)
    with StorageProbe(set()) as probe:
        services.purge_user_media(first.owner_id)
    assert probe.prefixes == [media_prefix(first.pk)]
    assert listed() == set()
    assert set(Media.objects.values_list("status", flat=True)) == {"deleted"}


def test_several_failing_media_are_all_counted_and_all_others_are_purged():
    first, second, third = account_with_three_media()
    blocked = {media_prefix(first.pk), media_prefix(third.pk)}
    with StorageProbe(blocked), pytest.raises(storage.ObjectDeletionError) as info:
        services.purge_user_media(first.owner_id)
    assert getattr(info.value, "remaining_media", None) == 2
    assert not (listed() & keys_of(second))


def test_a_purge_that_fully_succeeded_is_not_run_again():
    first, *_ = account_with_three_media()
    services.purge_user_media(first.owner_id)
    with StorageProbe(set()) as probe:
        services.purge_user_media(first.owner_id)
    assert probe.prefixes == []


def test_a_media_purged_by_a_concurrent_run_meanwhile_is_not_processed_again():
    first, second, _third = account_with_three_media()
    real = services._delete_objects
    calls: list[uuid.UUID] = []
    started = {"concurrent": False}

    def concurrent(media):
        calls.append(media.pk)
        if media.pk == first.pk and not started["concurrent"]:
            started["concurrent"] = True  # une autre exécution traite le compte pendant celle-ci
            services.purge_user_media(second.owner_id)
        real(media)

    with mock.patch.object(services, "_delete_objects", concurrent):
        services.purge_user_media(first.owner_id)
    assert calls.count(second.pk) == 1
    assert listed() == set()


def test_a_non_storage_error_on_one_media_still_lets_the_others_be_purged():
    first, second, _third = account_with_three_media()
    real = services._delete_objects

    def broken(media):
        if media.pk == first.pk:
            raise RuntimeError("bug")
        real(media)

    with mock.patch.object(services, "_delete_objects", broken), pytest.raises(RuntimeError):
        services.purge_user_media(first.owner_id)
    assert not (listed() & keys_of(second))


def test_the_task_gives_up_with_the_number_of_media_left_and_no_key(settings, caplog):
    settings.MEDIA_PROCESS_MAX_RETRIES = 1
    first, *_ = account_with_three_media()
    with StorageProbe({media_prefix(first.pk)}), caplog.at_level(logging.ERROR):
        result = purge_user_media.apply(args=[first.owner_id], throw=False)
    assert result.failed()
    records = [r for r in caplog.records if r.getMessage() == "media_purge_gave_up"]
    assert len(records) == 1
    assert records[0].user_id == first.owner_id
    assert records[0].remaining_media == 1
    assert str(first.pk) not in caplog.text
    assert "masters/" not in caplog.text


def test_the_task_succeeds_once_the_failure_is_lifted(settings):
    settings.MEDIA_PROCESS_MAX_RETRIES = 3
    first, *_ = account_with_three_media()
    real = storage.S3ObjectStorage.delete_prefix
    state = {"n": 0}

    def flaky(store, prefix):
        state["n"] += 1
        if prefix == media_prefix(first.pk) and state["n"] <= 1:
            raise storage.ObjectDeletionError(((f"{prefix}200.webp", "AccessDenied"),))
        return real(store, prefix)

    with mock.patch.object(storage.S3ObjectStorage, "delete_prefix", flaky):
        result = purge_user_media.apply(args=[first.owner_id], throw=False)
    assert result.successful()
    assert listed() == set()


def test_giving_up_on_an_unknown_media_is_a_no_op():
    services.give_up_processing(uuid.uuid4())  # aucun média : ni erreur ni état créé
    assert Media.objects.count() == 0


def test_master_key_applies_the_same_identifier_validation_as_master_prefix():
    with pytest.raises(ValueError):
        master_key("../x")
    with pytest.raises(ValueError):
        variant_key("../x", 200)
    media_id = uuid.uuid4()
    assert master_key(media_id) == f"masters/{media_id}.webp"


def test_a_provider_error_on_one_media_is_counted_and_the_others_are_purged():
    first, second, _third = account_with_three_media()
    real = services._delete_objects

    def unavailable(media):
        if media.pk == first.pk:
            raise OSError("connexion coupée")
        real(media)

    with (
        mock.patch.object(services, "_delete_objects", unavailable),
        pytest.raises(services.PurgeIncompleteError) as info,
    ):
        services.purge_user_media(first.owner_id)
    assert info.value.remaining_media == 1
    assert not (listed() & keys_of(second))
