"""Suppression RGPD : l'anonymisation d'un compte supprime ses médias."""

import importlib
from unittest import mock

import pytest
from botocore.exceptions import EndpointConnectionError

from apps.accounts import services as account_services
from apps.core.events import clear_handlers, handlers_for
from apps.core.models import OutboxEvent
from apps.listings import events, services, storage
from apps.listings.models import Media, variant_key
from apps.listings.tasks import process_media
from apps.listings.tests.helpers import (
    OTHER_PHONE,
    client_for,
    make_image_bytes,
    make_user,
    media_url,
)

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("s3")]


def ready_media(owner, body: bytes | None = None) -> Media:
    media = Media.objects.create(
        owner=owner,
        content_type="image/jpeg",
        declared_size=10,
        original_key=f"uploads/{owner.pk}/{Media._meta.pk.default()}",
        status=Media.Status.UPLOADED,
    )
    storage.get_storage().put(
        media.original_key, body or make_image_bytes(), content_type="image/jpeg"
    )
    process_media(str(media.pk))
    media.refresh_from_db()
    return media


def run_account_anonymized_handlers(user_id: int) -> None:
    clear_handlers()
    importlib.reload(events)
    handlers = handlers_for("account.anonymized")
    assert handlers, "le module listings doit consommer account.anonymized"
    for handler in handlers:
        handler("evt-x", {"user_id": user_id})


def exists(key: str) -> bool:
    return storage.get_storage().head(key) is not None


def test_anonymizing_an_account_deletes_its_media_objects():
    user = make_user()
    ready = ready_media(user)
    pending = Media.objects.create(
        owner=user, content_type="image/png", declared_size=5, original_key="uploads/1/p"
    )
    storage.get_storage().put(pending.original_key, b"x", content_type="image/png")
    account_services.anonymize_account(user)
    assert OutboxEvent.objects.filter(event_type="account.anonymized").exists()

    run_account_anonymized_handlers(user.pk)

    for width in (200, 600, 1200):
        assert not exists(variant_key(ready.pk, width))
    assert not exists(pending.original_key)
    for media in (ready, pending):
        media.refresh_from_db()
        assert media.status == "deleted"
        assert services.variant_urls(media) == {}


def test_other_accounts_media_are_untouched():
    user, other = make_user(), make_user(OTHER_PHONE)
    mine, theirs = ready_media(user), ready_media(other)
    run_account_anonymized_handlers(user.pk)
    theirs.refresh_from_db()
    assert theirs.status == Media.Status.READY
    assert exists(variant_key(theirs.pk, 200))
    assert not exists(variant_key(mine.pk, 200))


def test_purge_is_idempotent_and_deleted_media_are_not_served():
    user = make_user()
    media = ready_media(user)
    run_account_anonymized_handlers(user.pk)
    run_account_anonymized_handlers(user.pk)
    assert client_for(user).get(media_url(media.pk)).status_code == 404


def test_purge_retries_when_the_storage_is_down():
    user = make_user()
    media = ready_media(user)
    store = storage.get_storage()
    down = EndpointConnectionError(endpoint_url="http://s3.invalid")
    with mock.patch.object(type(store), "delete", side_effect=down):
        run_account_anonymized_handlers(user.pk)  # échoue (tâche rejouable)
    run_account_anonymized_handlers(user.pk)  # redélivrance
    assert not exists(variant_key(media.pk, 200))


def test_a_worker_finishing_after_the_purge_does_not_leave_objects_behind():
    user = make_user()
    media = Media.objects.create(
        owner=user,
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
            run_account_anonymized_handlers(
                user.pk
            )  # le compte est anonymisé pendant le traitement

    with mock.patch.object(type(store), "put", put_then_purge):
        process_media(str(media.pk))
    media.refresh_from_db()
    assert media.status == "deleted"
    for width in (200, 600, 1200):
        assert not exists(variant_key(media.pk, width))
