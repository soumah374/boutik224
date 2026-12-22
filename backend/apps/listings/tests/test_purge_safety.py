"""BE-021-b (M1, M2, m3) : la purge du stockage ne laisse jamais d'objet sans le dire et ne peut
pas effacer autre chose que les objets d'un média."""

import logging
import uuid
from unittest import mock

import pytest

from apps.listings import services, storage
from apps.listings.models import Media, master_key, master_prefix, media_prefix, variant_key
from apps.listings.tasks import process_media, purge_user_media
from apps.listings.tests.helpers import make_image_bytes, make_user

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]

UID = "3f2b8c1e-9d4a-4b6f-8e21-5a7c0d9e1f34"
OTHER = "3f2b8c1e-9d4a-4b6f-8e21-5a7c0d9e1f35"  # même début, autre identifiant
SENTINELS = (
    f"media/{UID}/200.webp",
    f"media/{OTHER}/200.webp",
    f"masters/{UID}.webp",
    f"masters/{OTHER}.webp",
    f"uploads/1/{UID}",
)


def s3_store() -> storage.S3ObjectStorage:
    store = storage.get_storage()
    assert isinstance(store, storage.S3ObjectStorage)
    return store


def exists(key: str) -> bool:
    return storage.get_storage().head(key) is not None


def put_all(*keys: str) -> None:
    for key in keys:
        storage.get_storage().put(key, b"x", content_type="image/webp")


def listed() -> set[str]:
    store = s3_store()
    pages = store._client.get_paginator("list_objects_v2").paginate(Bucket=store.bucket)
    return {item["Key"] for page in pages for item in page.get("Contents", [])}


# --- M2 : préfixes ------------------------------------------------------------------------------


def test_prefix_builders_are_the_single_source_of_truth():
    assert media_prefix(UID) == f"media/{UID}/"
    assert master_prefix(UID) == f"masters/{UID}"
    assert media_prefix(uuid.UUID(UID)) == media_prefix(UID)
    assert variant_key(UID, 200).startswith(media_prefix(UID))
    assert master_key(UID).startswith(master_prefix(UID))


@pytest.mark.parametrize("bad", ["", "not-a-uuid", "../x", UID.upper(), "media/"])
def test_prefix_builders_refuse_a_malformed_identifier(bad):
    with pytest.raises(ValueError, match="identifiant"):
        media_prefix(bad)
    with pytest.raises(ValueError, match="identifiant"):
        master_prefix(bad)


BAD_PREFIXES = [
    "",
    "/",
    "media/",
    "media",
    "masters/",
    "masters",
    "uploads/",
    f"media/{UID}",  # sans « / » final : voisin possible
    f"media/{UID}//",
    f"media/{UID}/200.webp",
    f"media/{UID[:8]}/",
    f"media/{UID[:-1]}/",
    f"media/{UID.upper()}/",
    f"masters/{UID[:-1]}",
    f"masters/{UID}/",
    f"masters/{UID}.webp",
    f"uploads/1/{UID}",
    f"media/../masters/{UID}",
    f"media/{UID}/../{OTHER}/",
    "media/../",
    "../",
    f" media/{UID}/",
    f"media/{UID}/\n",
]


@pytest.mark.parametrize("bad", BAD_PREFIXES, ids=repr)
def test_delete_prefix_refuses_anything_but_a_media_prefix(bad):
    put_all(*SENTINELS)
    with pytest.raises(storage.InvalidPrefixError):
        storage.get_storage().delete_prefix(bad)
    assert listed() == set(SENTINELS)  # rien n'a été supprimé


def test_delete_prefix_removes_only_the_objects_of_that_media():
    put_all(*SENTINELS, f"media/{UID}/400.webp", f"media/{UID}-copy/200.webp")
    storage.get_storage().delete_prefix(media_prefix(UID))
    assert listed() == {
        f"media/{OTHER}/200.webp",
        f"masters/{UID}.webp",
        f"masters/{OTHER}.webp",
        f"uploads/1/{UID}",
        f"media/{UID}-copy/200.webp",
    }
    storage.get_storage().delete_prefix(media_prefix(UID))  # rejouable


def test_delete_prefix_accepts_the_exact_master_prefix():
    put_all(*SENTINELS)
    storage.get_storage().delete_prefix(master_prefix(UID))
    assert not exists(f"masters/{UID}.webp")
    assert exists(f"masters/{OTHER}.webp")
    assert exists(f"media/{UID}/200.webp")


def test_purging_a_media_leaves_a_neighbouring_prefix_untouched():
    """m3 : « media/<id> » sans « / » final effacerait aussi un voisin."""
    media = Media.objects.create(
        owner=make_user(),
        content_type="image/jpeg",
        declared_size=1,
        original_key="uploads/1/orig",
        status="ready",
    )
    neighbour = f"media/{media.pk}-copy/200.webp"
    sibling = f"media/{str(media.pk)[:-1]}/200.webp"
    put_all(variant_key(media.pk, 200), master_key(media.pk), neighbour, sibling)
    services.purge_user_media(media.owner_id)
    assert listed() == {neighbour, sibling}


# --- M1 : échecs par objet ----------------------------------------------------------------------


def errors_for(keys, code="AccessDenied"):
    return {"Errors": [{"Key": k, "Code": code, "Message": "detail-secret-xyz"} for k in keys]}


def test_a_per_object_failure_raises_a_typed_error_without_leaking_details(settings):
    put_all(f"media/{UID}/200.webp", f"media/{UID}/400.webp")
    store = s3_store()
    with (
        mock.patch.object(
            store._client, "delete_objects", return_value=errors_for([f"media/{UID}/200.webp"])
        ),
        pytest.raises(storage.ObjectDeletionError) as raised,
    ):
        store.delete_prefix(media_prefix(UID))
    assert raised.value.failures == ((f"media/{UID}/200.webp", "AccessDenied"),)
    assert "detail-secret-xyz" not in str(raised.value)
    assert settings.S3_SECRET_ACCESS_KEY not in str(raised.value)


def test_pagination_over_a_thousand_objects_deletes_every_page():
    keys = [f"media/{UID}/{index}.webp" for index in range(2100)]
    put_all(*keys, *SENTINELS[1:])
    store = s3_store()
    real = store._client.delete_objects
    sizes: list[int] = []

    def spy(**kwargs):
        sizes.append(len(kwargs["Delete"]["Objects"]))
        return real(**kwargs)

    with mock.patch.object(store._client, "delete_objects", side_effect=spy):
        store.delete_prefix(media_prefix(UID))
    assert sizes == [1000, 1000, 100]
    assert listed() == set(SENTINELS[1:])


def test_a_failure_on_one_page_does_not_stop_the_other_pages_and_is_reported():
    put_all(*[f"media/{UID}/{index}.webp" for index in range(2100)])
    store = s3_store()
    real = store._client.delete_objects
    calls = {"n": 0}

    def fail_second_page(**kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            return errors_for([kwargs["Delete"]["Objects"][0]["Key"]], "InternalError")
        return real(**kwargs)

    with (
        mock.patch.object(store._client, "delete_objects", side_effect=fail_second_page),
        pytest.raises(storage.ObjectDeletionError) as raised,
    ):
        store.delete_prefix(media_prefix(UID))
    assert calls["n"] == 3
    assert len(raised.value.failures) == 1
    assert len(listed()) == 1000  # seule la 2e page, non supprimée, reste


# --- M1 : tâches (réessais bornés puis trace) ---------------------------------------------------


def ready_media_with_objects() -> Media:
    media = Media.objects.create(
        owner=make_user(),
        content_type="image/jpeg",
        declared_size=1,
        original_key="uploads/1/orig",
        status="ready",
    )
    put_all(variant_key(media.pk, 200), variant_key(media.pk, 400), master_key(media.pk))
    return media


def failing(times: int | None):
    """Remplace `delete_prefix` : échoue `times` fois (toujours si None) puis fonctionne."""
    real = storage.S3ObjectStorage.delete_prefix
    state = {"n": 0}

    def wrapper(self, prefix):
        state["n"] += 1
        if times is None or state["n"] <= times:
            raise storage.ObjectDeletionError(((f"{prefix}200.webp", "AccessDenied"),))
        return real(self, prefix)

    return mock.patch.object(storage.S3ObjectStorage, "delete_prefix", wrapper), state


def test_the_purge_task_retries_after_an_incomplete_deletion_then_succeeds(settings):
    settings.MEDIA_PROCESS_MAX_RETRIES = 3
    media = ready_media_with_objects()
    patch, state = failing(2)
    with patch:
        result = purge_user_media.apply(args=[media.owner_id], throw=False)
    assert result.successful()
    assert state["n"] == 3
    assert listed() == set()


def test_the_purge_task_gives_up_after_bounded_retries_and_leaves_a_structured_trace(
    settings, caplog
):
    settings.MEDIA_PROCESS_MAX_RETRIES = 2
    media = ready_media_with_objects()
    patch, state = failing(None)
    with patch, caplog.at_level(logging.ERROR):
        result = purge_user_media.apply(args=[media.owner_id], throw=False)
    assert result.failed()  # jamais « réussie » avec des objets restants
    assert state["n"] == 3  # 1 essai + 2 réessais
    records = [r for r in caplog.records if r.getMessage() == "media_purge_gave_up"]
    assert len(records) == 1
    assert records[0].user_id == media.owner_id
    assert records[0].failed_objects == 1
    assert "AccessDenied" in records[0].error_codes
    assert "detail-secret-xyz" not in caplog.text


def late_worker_race(settings):
    """Un worker termine après la purge RGPD : le média est « deleted » avec ses objets recréés."""
    media = Media.objects.create(
        owner=make_user(),
        content_type="image/jpeg",
        declared_size=10,
        original_key="uploads/1/race",
        status=Media.Status.UPLOADED,
    )
    store = storage.get_storage()
    store.put(media.original_key, make_image_bytes(), content_type="image/jpeg")
    real_put = type(store).put
    state = {"purged": False}

    def put_then_purge(self, key, data, *, content_type):
        real_put(self, key, data, content_type=content_type)
        if not state["purged"]:
            state["purged"] = True
            Media.objects.filter(pk=media.pk).update(status=Media.Status.DELETED)

    return media, mock.patch.object(type(store), "put", put_then_purge)


def test_a_late_worker_whose_cleanup_fails_is_retried_until_no_object_is_left(settings):
    settings.MEDIA_PROCESS_MAX_RETRIES = 3
    media, racing = late_worker_race(settings)
    failure, state = failing(1)
    with racing, failure:
        process_media.apply(args=[str(media.pk)], throw=False)
    assert state["n"] >= 2  # la reprise refait le nettoyage d'un média déjà supprimé
    assert {k for k in listed() if k.startswith(("media/", "masters/"))} == set()


def test_a_late_worker_that_cannot_clean_up_leaves_a_structured_trace(settings, caplog):
    settings.MEDIA_PROCESS_MAX_RETRIES = 1
    media, racing = late_worker_race(settings)
    failure, _state = failing(None)
    with racing, failure, caplog.at_level(logging.ERROR):
        process_media.apply(args=[str(media.pk)], throw=False)
    records = [r for r in caplog.records if r.getMessage() == "media_cleanup_gave_up"]
    assert len(records) == 1
    assert records[0].media_id == str(media.pk)
