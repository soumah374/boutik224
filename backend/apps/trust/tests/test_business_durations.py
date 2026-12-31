"""Délais de contestation et d'avis réglables (BE-065) : ceux ouverts ne sont pas raccourcis."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from freezegun import freeze_time

from apps.core.tests.durations import enter

from .factories import ConfirmedTransactionFactory
from .helpers import URL, client_for, make_client
from .sms_helpers import dispute_url

pytestmark = pytest.mark.django_db

REVIEWS = "/api/v1/reviews/"


def confirmed(day: str, **kwargs):
    with freeze_time(f"2027-01-{day}T10:00:00Z"):
        return ConfirmedTransactionFactory(**kwargs)


def dispute(subject):
    return client_for(subject.client).post(
        dispute_url(subject.pk), {"reason": "Jamais venu."}, format="json"
    )


def review(subject):
    body = {"transaction_id": subject.pk, "rating": 4}
    return client_for(subject.client).post(REVIEWS, body, format="json")


def test_a_shorter_dispute_window_applies_to_the_next_visits_only():
    before = confirmed("01")
    enter("dispute_window", 1, at="2027-01-02T00:00:00Z")
    after = confirmed("02")

    with freeze_time("2027-01-07T10:00:00Z"):
        assert dispute(before).status_code == 201
        refused = dispute(after)

    assert refused.json()["code"] == "dispute_window_closed"
    assert refused.json()["message"] == "Le délai de 1 jour pour contester est dépassé."


def test_a_shorter_review_window_applies_to_the_next_visits_only():
    client = make_client()
    before = confirmed("01", client=client)
    enter("review_window", 2, at="2027-01-02T00:00:00Z")
    after = confirmed("02", client=client)

    with freeze_time("2027-01-20T10:00:00Z"):
        rows = client_for(client).get(URL).json()["results"]
        refused = review(after)
        assert review(before).status_code == 201

    assert {row["id"]: row["reviewable"] for row in rows} == {before.pk: True, after.pk: False}
    assert refused.json()["code"] == "review_window_closed"
    assert refused.json()["message"] == "Le délai de 2 jours pour donner un avis est dépassé."


def test_the_client_list_reads_the_windows_once():
    client = make_client()
    confirmed("01", client=client)
    enter("review_window", 2)
    api = client_for(client)

    with CaptureQueriesContext(connection) as one:
        api.get(URL)
    confirmed("02", client=client)
    confirmed("03", client=client)
    with CaptureQueriesContext(connection) as three:
        assert len(api.get(URL).json()["results"]) == 3

    assert len(three) == len(one)
