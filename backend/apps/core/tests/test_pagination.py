from base64 import b64encode
from urllib.parse import quote

import pytest
from rest_framework.generics import ListAPIView
from rest_framework.pagination import CursorPagination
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


# --- BE-003-a : comportement réel (M-3, m-1) -----------------------------------------------


def _seed(n: int) -> None:
    OutboxEvent.objects.bulk_create([OutboxEvent(event_type=f"e{i}", payload={}) for i in range(n)])


def _path(url: str) -> str:
    return url.split("testserver")[-1]


@pytest.mark.django_db
def test_default_page_returns_20_items_out_of_150():
    _seed(150)
    response = _get("/x")
    assert len(response.data["results"]) == 20
    assert response.data["next"] and response.data["previous"] is None


@pytest.mark.django_db
def test_limit_is_capped_at_100_out_of_150():
    _seed(150)
    assert len(_get("/x?limit=1000").data["results"]) == 100
    assert len(_get("/x?limit=100").data["results"]) == 100
    assert len(_get("/x?limit=7").data["results"]) == 7


@pytest.mark.django_db
@pytest.mark.parametrize("limit", ["0", "-1", "abc", ""])
def test_invalid_limit_falls_back_to_default_page_size(limit):
    _seed(30)
    assert len(_get(f"/x?limit={limit}").data["results"]) == 20


@pytest.mark.django_db
def test_invalid_cursor_is_a_404_with_common_error_format(api_client):
    from django.test import override_settings

    with override_settings(ROOT_URLCONF="apps.core.tests.urls_pagination"):
        response = api_client.get("/events/?cursor=zzz")
    assert response.status_code == 404
    assert response.json() == {
        "code": "not_found",
        "message": "Curseur non valide",
        "details": {},
    }


@pytest.mark.django_db
def test_previous_link_goes_back_to_the_first_page():
    _seed(45)
    page1 = _get("/x")
    page2 = _get(_path(page1.data["next"]))
    assert page2.data["previous"] is not None
    back = _get(_path(page2.data["previous"]))
    assert [r["id"] for r in back.data["results"]] == [r["id"] for r in page1.data["results"]]
    assert back.data["previous"] is None


@pytest.mark.django_db
def test_walking_all_pages_yields_each_row_once():
    _seed(45)
    seen: list[int] = []
    url: str | None = "/x"
    while url:
        page = _get(url)
        seen += [r["id"] for r in page.data["results"]]
        url = _path(page.data["next"]) if page.data["next"] else None
    assert len(seen) == len(set(seen)) == 45
    assert seen == sorted(seen, reverse=True)


def _cursor(query: str) -> str:
    return quote(b64encode(query.encode()).decode())


BROKEN_CURSORS = {
    "position_text": _cursor("p=abc"),
    "position_decimal": _cursor("p=1.5"),
    "position_nul": _cursor("p=\x00"),
    "position_huge": _cursor("p=" + "9" * 5000),
    "position_reversed": _cursor("r=1&p=abc"),
    "offset_text": _cursor("o=abc"),
    "offset_negative": _cursor("o=-1"),
    "reverse_text": _cursor("r=abc"),
    "not_base64": "%21%21%21",
    "not_ascii": "%C3%A9",
    "not_utf8": quote(b64encode(b"p=%ff%fe").decode()),
}


@pytest.mark.django_db
@pytest.mark.parametrize("cursor", BROKEN_CURSORS.values(), ids=BROKEN_CURSORS.keys())
def test_a_broken_cursor_is_never_a_server_error(cursor):
    OutboxEvent.objects.create(event_type="x", payload={})

    response = _get(f"/events/?cursor={cursor}")

    assert response.status_code in (200, 404)
    if response.status_code == 404:
        assert response.data["code"] == "not_found"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "name", ["position_text", "position_decimal", "position_nul", "position_reversed"]
)
def test_an_unusable_position_is_not_found(name):
    response = _get(f"/events/?cursor={BROKEN_CURSORS[name]}")

    assert response.status_code == 404
    assert response.data["code"] == "not_found"


@pytest.mark.django_db
def test_an_error_without_cursor_is_not_hidden(monkeypatch):
    """Seul un curseur fourni par le client explique l'échec ; le reste doit rester visible."""

    def broken(self, queryset, request, view=None):
        raise ValueError("défaut de programmation")

    monkeypatch.setattr(CursorPagination, "paginate_queryset", broken)

    with pytest.raises(ValueError):
        _get("/events/")


@pytest.mark.django_db
def test_an_error_behind_a_valid_cursor_is_not_hidden(monkeypatch):
    """BE-024-a (m7) : un curseur lisible n'explique pas l'échec, qui doit rester visible."""
    _seed(3)
    following = _path(_get("/x?limit=1").data["next"])

    def broken(self, queryset, request, view=None):
        raise ValueError("défaut de programmation")

    monkeypatch.setattr(CursorPagination, "paginate_queryset", broken)

    with pytest.raises(ValueError):
        _get(following)
