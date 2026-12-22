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
    # BE-021-a (n3) : reprise d'un échec « storage_error » (le service vérifie la raison).
    (S.FAILED, S.UPLOADED),
}


def make_media(status: str) -> Media:
    return Media.objects.create(
        owner=make_user(), content_type="image/jpeg", declared_size=10, status=status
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
