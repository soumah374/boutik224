"""BE-075 : versions courantes, ce qui reste à accepter, enregistrement de l'accord."""

from datetime import UTC, datetime
from typing import cast

import pytest
import redis
from freezegun import freeze_time
from rest_framework.test import APIClient

from apps.accounts.models import LegalAcceptance, User

from .factories import UserFactory
from .legal_helpers import (
    ACCEPT_URL,
    ME_URL,
    PRIVACY,
    PROFILE,
    PUBLIC_URL,
    TERMS,
    accept,
    client_of,
    publish,
    unpublish,
)

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _nothing_published(settings):
    unpublish(settings)


@pytest.fixture
def published(settings):
    publish(settings)
    return settings


def member(**kwargs) -> User:
    return cast(User, UserFactory(verified=True, **kwargs))


def rows(user=None) -> list[tuple[str, str, str]]:
    found = LegalAcceptance.objects.order_by("document", "version")
    if user is not None:
        found = found.filter(user=user)
    return list(found.values_list("document", "version", "context"))


def pending(user) -> list[dict[str, str]]:
    return client_of(user).get(ME_URL).json()["legal"]["pending"]


BOTH_PENDING = [
    {"document": "terms", "version": TERMS},
    {"document": "privacy", "version": PRIVACY},
]


# ------------------------------------------------------------------ rien de publié
def test_the_public_endpoint_says_that_nothing_is_published():
    response = APIClient().get(PUBLIC_URL)

    assert response.status_code == 200
    assert response.json() == {
        "published": False,
        "terms_version": None,
        "privacy_version": None,
        "public_profile_version": None,
    }


def test_nothing_is_asked_while_nothing_is_published():
    body = client_of(member()).get(ME_URL).json()

    assert body["legal"] == {"published": False, "pending": []}


def test_nothing_is_recorded_while_nothing_is_published():
    response = accept(member())

    assert response.status_code == 409
    assert response.json()["code"] == "legal_not_published"
    assert rows() == []


# ------------------------------------------------------------------ lecture
def test_the_public_endpoint_gives_the_current_versions(settings):
    publish(settings, terms_required="2027-01-01")
    settings.LEGAL_PUBLIC_PROFILE_VERSION = PROFILE

    body = APIClient().get(PUBLIC_URL).json()

    assert body == {
        "published": True,
        "terms_version": TERMS,
        "privacy_version": PRIVACY,
        "public_profile_version": PROFILE,
    }


def test_the_public_endpoint_ignores_an_invalid_session(published):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer perime")

    assert client.get(PUBLIC_URL).status_code == 200


def test_a_member_who_never_accepted_is_asked_for_both_documents(published):
    body = client_of(member()).get(ME_URL).json()

    assert body["legal"] == {"published": True, "pending": BOTH_PENDING}


def test_a_profile_update_answers_with_what_is_pending(published):
    body = client_of(member()).patch(ME_URL, {"full_name": "Aïssatou"}, format="json").json()

    assert body["legal"]["pending"] == BOTH_PENDING


def test_reading_the_profile_adds_no_query_while_nothing_is_published(django_assert_num_queries):
    client = client_of(member())

    with django_assert_num_queries(0):
        client.get(ME_URL)


def test_reading_the_profile_adds_one_query_once_published(published, django_assert_num_queries):
    user = member()
    accept(user)
    client = client_of(user)

    with django_assert_num_queries(1):
        client.get(ME_URL)


# ------------------------------------------------------------------ enregistrement
@freeze_time("2027-03-02 10:11:12")
def test_accepting_records_both_documents_with_their_date(published):
    user = member()

    response = accept(user)

    assert response.status_code == 200
    assert response.json() == {"published": True, "pending": []}
    assert rows(user) == [("privacy", PRIVACY, "signup"), ("terms", TERMS, "signup")]
    dates = set(LegalAcceptance.objects.values_list("accepted_at", flat=True))
    assert dates == {datetime(2027, 3, 2, 10, 11, 12, tzinfo=UTC)}
    assert pending(user) == []


def test_replaying_the_request_creates_no_duplicate_and_keeps_the_first_date(published):
    user = member()
    with freeze_time("2027-03-02"):
        accept(user)

    with freeze_time("2027-03-09"):
        response = accept(user)

    assert response.status_code == 200
    assert LegalAcceptance.objects.count() == 2
    assert {row.accepted_at.day for row in LegalAcceptance.objects.all()} == {2}


def test_a_minor_correction_is_not_asked_again(published):
    user = member()
    accept(user)

    publish(published, terms="2027-03-01.1", terms_required=TERMS)

    assert pending(user) == []


def test_an_important_change_is_asked_again_and_recorded_as_a_new_version(published):
    user = member()
    accept(user)
    publish(published, terms="2027-05-01")

    assert pending(user) == [{"document": "terms", "version": "2027-05-01"}]
    assert accept(user, terms="2027-05-01").status_code == 200
    assert rows(user) == [
        ("privacy", PRIVACY, "signup"),
        ("terms", TERMS, "signup"),
        ("terms", "2027-05-01", "new_version"),
    ]
    assert pending(user) == []


def test_an_agreement_to_a_correction_after_the_required_version_covers_it(published):
    publish(published, terms="2027-03-01.1", terms_required=TERMS)
    user = member()

    accept(user, terms="2027-03-01.1")

    assert pending(user) == []


@pytest.mark.parametrize(
    ("required", "current"),
    [("2027-03-01.9", "2027-03-01.10"), ("2027-03-01.2", "2027-03-01.11")],
)
def test_correction_numbers_are_compared_as_numbers(published, required, current):
    publish(published, terms=current, terms_required=required)
    user = member()

    accept(user, terms=current)

    assert pending(user) == []


def covered_privacy_and_pending_terms(settings) -> User:
    """Deux accords donnés, puis changement important des conditions et correction mineure de la
    politique : seules les conditions sont à accepter (M3, revue QA)."""
    user = member()
    accept(user)
    publish(settings, terms="2027-05-01", privacy="2027-02-01.1", privacy_required=PRIVACY)
    assert pending(user) == [{"document": "terms", "version": "2027-05-01"}]
    return user


def send(user, **payload):
    return client_of(user).post(ACCEPT_URL, payload, format="json")


RECORDED_AFTER_NEW_TERMS = [
    ("privacy", PRIVACY, "signup"),
    ("terms", TERMS, "signup"),
    ("terms", "2027-05-01", "new_version"),
]


@pytest.mark.parametrize(
    "privacy",
    [{}, {"privacy_version": "2027-02-01.1"}, {"privacy_version": PRIVACY}],
    ids=["non citée", "citée à jour", "citée dépassée"],
)
def test_nothing_is_written_for_a_document_already_covered(published, privacy):
    user = covered_privacy_and_pending_terms(published)

    response = send(user, terms_version="2027-05-01", **privacy)

    assert response.status_code == 200
    assert response.json()["pending"] == []
    assert rows(user) == RECORDED_AFTER_NEW_TERMS


def test_a_request_when_nothing_is_pending_writes_nothing(published):
    user = member()
    accept(user)
    publish(published, terms="2027-03-01.1", terms_required=TERMS)

    for payload in ({}, {"terms_version": "2027-03-01.1"}):
        assert send(user, **payload).status_code == 200
    assert LegalAcceptance.objects.count() == 2


@pytest.mark.parametrize(
    ("payload", "missing"),
    [
        ({}, {"terms_version": TERMS, "privacy_version": PRIVACY}),
        ({"terms_version": TERMS}, {"privacy_version": PRIVACY}),
        ({"privacy_version": PRIVACY}, {"terms_version": TERMS}),
    ],
)
def test_a_forgotten_pending_document_is_refused_and_nothing_is_recorded(
    published, payload, missing
):
    response = send(member(), **payload)

    assert response.status_code == 409
    assert response.json()["code"] == "legal_document_missing"
    assert response.json()["details"] == missing
    assert rows() == []


def test_a_refusal_names_the_pending_documents_only(published):
    user = covered_privacy_and_pending_terms(published)

    response = send(user, terms_version=TERMS, privacy_version="2027-02-01.1")

    assert response.status_code == 409
    assert response.json()["code"] == "legal_version_outdated"
    assert response.json()["details"] == {"terms_version": "2027-05-01"}
    assert LegalAcceptance.objects.count() == 2


def test_the_pending_version_is_the_current_one_not_the_required_one(published):
    publish(published, terms="2027-05-01.2", terms_required="2027-05-01")

    assert pending(member())[0] == {"document": "terms", "version": "2027-05-01.2"}


def test_an_acceptance_belongs_to_its_author_only(published):
    first, second = member(), member()
    accept(first)

    assert pending(second) == BOTH_PENDING


@pytest.mark.parametrize("role", [User.Role.PRO, User.Role.AMBASSADOR, User.Role.MODERATOR])
def test_every_role_follows_the_same_rules(published, role):
    user = member(role=role, is_staff=role in User.STAFF_ROLES)

    assert pending(user) == BOTH_PENDING
    assert accept(user).status_code == 200


def test_a_missing_agreement_blocks_no_other_call(published):
    response = client_of(member()).patch(ME_URL, {"full_name": "Fanta"}, format="json")

    assert response.status_code == 200


# ------------------------------------------------------------------ refus
@pytest.mark.parametrize(
    ("terms", "privacy"),
    [
        ("2027-01-01", PRIVACY),
        ("2030-01-01", PRIVACY),
        (TERMS, "2027-01-01"),
        (TERMS, "nimporte"),
    ],
    ids=["dépassée", "inconnue", "politique dépassée", "forme inconnue"],
)
def test_an_unknown_or_outdated_version_is_refused_and_nothing_is_recorded(
    published, terms, privacy
):
    response = accept(member(), terms=terms, privacy=privacy)

    assert response.status_code == 409
    assert response.json()["code"] == "legal_version_outdated"
    assert response.json()["details"] == {"terms_version": TERMS, "privacy_version": PRIVACY}
    assert rows() == []


@pytest.mark.parametrize(
    "payload",
    [
        {"terms_version": None, "privacy_version": PRIVACY},
        {"terms_version": 20270301, "privacy_version": PRIVACY},
        {"terms_version": "", "privacy_version": PRIVACY},
        {"terms_version": "x" * 21, "privacy_version": PRIVACY},
        {"terms_version": TERMS, "privacy_version": PRIVACY, "context": "signup"},
    ],
)
def test_a_malformed_request_is_refused(published, payload):
    response = client_of(member()).post(ACCEPT_URL, payload, format="json")

    assert response.status_code == 400
    assert response.json()["code"] == "validation_error"
    assert rows() == []


def test_accepting_requires_a_session(published):
    assert APIClient().post(ACCEPT_URL, {}, format="json").status_code == 401


@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
def test_the_api_offers_no_way_to_change_or_erase_an_acceptance(published, method):
    assert getattr(client_of(member()), method)(ACCEPT_URL).status_code == 405


def test_the_two_documents_are_recorded_together_or_not_at_all(published, monkeypatch):
    create = LegalAcceptance.objects.create

    def fail_on_the_second(**fields):
        if fields["document"] == "privacy":
            raise RuntimeError("panne")
        return create(**fields)

    monkeypatch.setattr(LegalAcceptance.objects, "create", fail_on_the_second)

    with pytest.raises(RuntimeError):
        accept(member())
    assert rows() == []


# ------------------------------------------------------------------ quota
def test_writing_has_a_quota_per_member(published):
    published.LEGAL_ACCEPTANCE_LIMIT = 2
    user = member()

    assert [accept(user).status_code for _ in range(2)] == [200, 200]
    refused = accept(user)

    assert refused.status_code == 429
    assert refused.json()["code"] == "rate_limited"
    assert int(refused["Retry-After"]) > 0
    assert accept(member()).status_code == 200


def test_accepting_does_not_depend_on_redis(published, monkeypatch):
    def down(*args, **kwargs):
        raise redis.RedisError

    monkeypatch.setattr("apps.accounts.legal_services.hit", down)

    assert accept(member()).status_code == 200


@pytest.mark.parametrize(
    "body",
    ['{"terms_version": 1}', '{"inconnu": 1}', "[]", "pas du JSON"],
    ids=["type", "champ inconnu", "pas un objet", "illisible"],
)
def test_refused_requests_are_limited_too(published, body):
    published.LEGAL_ACCEPTANCE_LIMIT = 2
    client = client_of(member())

    def send_raw():
        return client.post(ACCEPT_URL, body, content_type="application/json")

    assert [send_raw().status_code for _ in range(2)] == [400, 400]
    assert send_raw().status_code == 429
