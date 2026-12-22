"""Machine d'états du média : une seule méthode de transition."""

import itertools

import pytest

from apps.listings.errors import InvalidMediaTransitionError
from apps.listings.models import Media
from apps.listings.tests.helpers import make_user

pytestmark = pytest.mark.django_db

S = Media.Status
DELETED = "deleted"  # compte anonymisé : objets supprimés (état final, atteignable de partout)
ALLOWED = {
    (S.PENDING, DELETED),
    (S.UPLOADED, DELETED),
    (S.READY, DELETED),
    (S.FAILED, DELETED),
    (S.PENDING, S.UPLOADED),
    (S.PENDING, S.FAILED),
    (S.UPLOADED, S.READY),
    (S.UPLOADED, S.FAILED),
}


def make_media(status: str, failure_reason: str = "") -> Media:
    return Media.objects.create(
        owner=make_user(),
        content_type="image/jpeg",
        declared_size=10,
        status=status,
        failure_reason=failure_reason,
    )


@pytest.mark.parametrize(("source", "target"), sorted(ALLOWED))
def test_allowed_transitions(source, target):
    media = make_media(source)
    media.transition_to(target)
    media.refresh_from_db()
    assert media.status == target


@pytest.mark.parametrize(
    ("source", "target"),
    [pair for pair in itertools.product([*S.values, DELETED], repeat=2) if pair not in ALLOWED],
)
def test_forbidden_transitions(source, target):
    media = make_media(source)
    with pytest.raises(InvalidMediaTransitionError):
        media.transition_to(target)
    media.refresh_from_db()
    assert media.status == source


def test_a_storage_error_failure_can_be_resumed():
    """BE-021-a (n3) : la reprise est une transition du modèle, réservée à `storage_error`."""
    media = make_media(S.FAILED, "storage_error")
    media.transition_to(S.UPLOADED)
    media.refresh_from_db()
    assert media.status == S.UPLOADED


@pytest.mark.parametrize("reason", ["", "invalid_image", "file_too_large", "upload_missing"])
def test_any_other_failure_can_never_be_reopened(reason):
    """BE-021-b (m1) : un refus de fichier ne repasse jamais en « envoyé », même hors service."""
    media = make_media(S.FAILED, reason)
    with pytest.raises(InvalidMediaTransitionError):
        media.transition_to(S.UPLOADED)
    media.refresh_from_db()
    assert media.status == S.FAILED
