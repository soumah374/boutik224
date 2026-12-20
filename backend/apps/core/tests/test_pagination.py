import pytest
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.serializers import ModelSerializer
from rest_framework.test import APIRequestFactory

from apps.core.models import OutboxEvent
from apps.core.pagination import DefaultCursorPagination


class _Serializer(ModelSerializer):
    class Meta:
        model = OutboxEvent
        fields = ["id", "event_type"]


class _View(ListAPIView):
    permission_classes = [AllowAny]
    authentication_classes: list = []
    queryset = OutboxEvent.objects.all()
    serializer_class = _Serializer


def _get(url: str):
    return _View.as_view()(APIRequestFactory().get(url))


def test_default_pagination_class_is_cursor_based():
    from django.conf import settings

    assert (
        settings.REST_FRAMEWORK["DEFAULT_PAGINATION_CLASS"]
        == "apps.core.pagination.DefaultCursorPagination"
    )
    assert DefaultCursorPagination.page_size == 20


@pytest.mark.django_db
def test_cursor_pagination_walks_all_pages_newest_first():
    for i in range(5):
        OutboxEvent.objects.create(event_type=f"e{i}", payload={})
    page1 = _get("/x?limit=2")
    assert [r["event_type"] for r in page1.data["results"]] == ["e4", "e3"]
    assert page1.data["next"] and page1.data["previous"] is None
    assert set(page1.data) == {"next", "previous", "results"}

    page2 = _get(page1.data["next"].split("testserver")[-1])
    assert [r["event_type"] for r in page2.data["results"]] == ["e2", "e1"]
    page3 = _get(page2.data["next"].split("testserver")[-1])
    assert [r["event_type"] for r in page3.data["results"]] == ["e0"]
    assert page3.data["next"] is None


@pytest.mark.django_db
def test_page_size_is_capped():
    for i in range(3):
        OutboxEvent.objects.create(event_type=f"e{i}", payload={})
    assert DefaultCursorPagination.max_page_size == 100
    assert len(_get("/x?limit=100000").data["results"]) == 3
