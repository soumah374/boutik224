"""BE-075 : accord pour que les informations de la vitrine soient publiques (FE-030)."""

from typing import cast

import pytest

from apps.accounts.models import LegalAcceptance, User
from apps.accounts.tests.factories import UserFactory
from apps.accounts.tests.legal_helpers import PROFILE, publish, unpublish
from apps.shops.models import Shop

from .helpers import SHOPS_URL, client_for, make_refs, shop_url, valid_payload

pytestmark = pytest.mark.django_db

FIELD = "public_profile_consent_version"


@pytest.fixture(autouse=True)
def _published(settings):
    unpublish(settings)
    settings.LEGAL_PUBLIC_PROFILE_VERSION = PROFILE


@pytest.fixture
def refs():
    return make_refs()


def make_client() -> User:
    return cast(User, UserFactory(verified=True))


def post(user, refs, **overrides):
    return client_for(user).post(SHOPS_URL, valid_payload(refs, **overrides), format="json")


def nothing_happened(user) -> None:
    assert not Shop.objects.exists()
    assert not LegalAcceptance.objects.exists()
    assert User.objects.get(pk=user.pk).role == User.Role.CLIENT


def test_creating_a_shop_records_the_agreement_shown(refs):
    user = make_client()

    assert post(user, refs, **{FIELD: PROFILE}).status_code == 201

    assert list(LegalAcceptance.objects.values_list("user", "document", "version", "context")) == [
        (user.pk, "public_profile", PROFILE, "shop_creation")
    ]


def test_the_current_application_which_sends_nothing_still_works(refs, settings):
    publish(settings)

    assert post(make_client(), refs).status_code == 201

    assert not LegalAcceptance.objects.exists()


@pytest.mark.parametrize("version", ["2026-01-01", "2030-01-01", "texte"])
def test_an_unknown_or_outdated_version_creates_nothing(refs, version):
    user = make_client()

    response = post(user, refs, **{FIELD: version})

    assert response.status_code == 409
    assert response.json()["code"] == "legal_version_outdated"
    assert response.json()["details"] == {FIELD: PROFILE}
    nothing_happened(user)


def test_a_version_sent_while_none_is_published_creates_nothing(refs, settings):
    unpublish(settings)
    user = make_client()

    response = post(user, refs, **{FIELD: PROFILE})

    assert response.status_code == 409
    assert response.json()["code"] == "legal_not_published"
    nothing_happened(user)


@pytest.mark.parametrize("value", ["", None, 20270115, "x" * 21])
def test_a_malformed_value_is_refused(refs, value):
    user = make_client()

    response = post(user, refs, **{FIELD: value})

    assert response.status_code == 400
    assert FIELD in response.json()["details"]
    nothing_happened(user)


def test_a_refused_second_shop_records_nothing_more(refs):
    user = make_client()
    post(user, refs, **{FIELD: PROFILE})

    assert post(user, refs, **{FIELD: PROFILE}).status_code == 409

    assert LegalAcceptance.objects.count() == 1


def test_the_agreement_cannot_be_sent_when_updating_a_shop(refs):
    user = make_client()
    shop_id = post(user, refs).json()["id"]

    response = client_for(user).patch(shop_url(shop_id), {FIELD: PROFILE}, format="json")

    assert response.status_code == 400
    assert not LegalAcceptance.objects.exists()


@pytest.mark.parametrize("published_version", [PROFILE, ""], ids=["dépassée", "rien de publié"])
def test_a_refused_version_does_not_use_up_the_creation_quota(refs, settings, published_version):
    """La personne n'y est pour rien : elle recharge la version et recommence (m2, revue QA)."""
    settings.SHOP_CREATE_LIMIT = 1
    settings.LEGAL_PUBLIC_PROFILE_VERSION = published_version
    user = make_client()
    for _ in range(3):
        assert post(user, refs, **{FIELD: "2026-01-01"}).status_code == 409

    assert post(user, refs).status_code == 201
