import pytest

COMMUNES_URL = "/api/v1/ref/communes/"
CATEGORIES_URL = "/api/v1/ref/categories/"
TRADES_URL = "/api/v1/ref/trades/"
ALL_URLS = [COMMUNES_URL, CATEGORIES_URL, TRADES_URL]


@pytest.mark.parametrize("url", ALL_URLS)
def test_lists_are_public_and_return_200(api_client, loaded, url):
    response = api_client.get(url)
    assert response.status_code == 200


def test_communes_nest_their_quartiers_in_display_order(api_client, loaded):
    data = api_client.get(COMMUNES_URL).json()
    assert [c["code"] for c in data] == ["kaloum", "dixinn", "matam", "ratoma", "matoto"]
    kaloum = data[0]
    assert kaloum["name"] == "Kaloum"
    assert set(kaloum["centroid"]) == {"lat", "lng"}
    assert len(kaloum["quartiers"]) == 7
    quartier = kaloum["quartiers"][0]
    assert set(quartier) == {"code", "name", "centroid"}
    assert sum(len(c["quartiers"]) for c in data) == 38
    assert "id" not in kaloum


def test_categories_are_a_tree(api_client, loaded):
    data = api_client.get(CATEGORIES_URL).json()
    assert len(data) == 6
    assert data[0]["code"] == "alimentation"
    assert data[0]["name"] == "Alimentation"
    assert len(data[0]["children"]) == 5
    assert set(data[0]["children"][0]) == {"code", "name"}
    assert sum(len(c["children"]) + 1 for c in data) == 29


def test_trades_list(api_client, loaded):
    data = api_client.get(TRADES_URL).json()
    assert len(data) == 20
    assert set(data[0]) == {"code", "name"}
    assert "couture" in [t["code"] for t in data]


def test_lists_are_not_paginated(api_client, loaded):
    data = api_client.get(TRADES_URL).json()
    assert isinstance(data, list)


def test_inactive_entries_are_hidden(api_client, loaded):
    from django.apps import apps

    apps.get_model("referentials", "Trade").objects.filter(code="couture").update(is_active=False)
    codes = [t["code"] for t in api_client.get(TRADES_URL).json()]
    assert "couture" not in codes
    assert len(codes) == 19


def test_empty_database_returns_empty_lists(api_client, db):
    assert api_client.get(TRADES_URL).json() == []


@pytest.mark.parametrize("url", ALL_URLS)
@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_write_methods_are_refused(api_client, loaded, url, method):
    response = getattr(api_client, method)(url, {}, format="json")
    assert response.status_code == 405
    assert response.json()["code"] == "method_not_allowed"


@pytest.mark.parametrize("url", ALL_URLS)
def test_response_carries_cache_headers(api_client, loaded, url):
    response = api_client.get(url)
    assert response["ETag"].startswith('"')
    assert "max-age=" in response["Cache-Control"]
    assert "public" in response["Cache-Control"]


@pytest.mark.parametrize("url", ALL_URLS)
def test_matching_etag_returns_304_without_body(api_client, loaded, url):
    etag = api_client.get(url)["ETag"]
    response = api_client.get(url, HTTP_IF_NONE_MATCH=etag)
    assert response.status_code == 304
    assert response.content == b""
    assert response["ETag"] == etag


def test_stale_etag_returns_full_body(api_client, loaded):
    response = api_client.get(TRADES_URL, HTTP_IF_NONE_MATCH='"obsolete"')
    assert response.status_code == 200


def test_unversioned_path_without_slash_redirects(api_client, loaded):
    response = api_client.get("/api/v1/ref/trades")
    assert response.status_code == 301
    assert response["Location"] == TRADES_URL
