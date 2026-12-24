"""Contrat OpenAPI des annonces (BE-024)."""

import pytest
from drf_spectacular.generators import SchemaGenerator

BASE = "/api/v1/listings/"
DETAIL = "/api/v1/listings/{listing_id}/"


@pytest.fixture(scope="module")
def schema():
    return SchemaGenerator().get_schema(request=None, public=True)


def operation(schema, path: str, method: str) -> dict:
    return schema["paths"][path][method]


def body_of(schema, path: str, method: str, status: str) -> dict:
    content = operation(schema, path, method)["responses"][status]["content"]
    ref = content["application/json"]["schema"]["$ref"]
    return schema["components"]["schemas"][ref.rsplit("/", 1)[1]]


@pytest.mark.parametrize(
    ("path", "method", "operation_id", "statuses"),
    [
        (BASE, "post", "listings_create", {"201", "400", "401", "403", "404", "409", "422"}),
        (f"{BASE}mine/", "get", "listings_mine", {"200", "400", "401"}),
        (DETAIL, "get", "listings_retrieve", {"200", "404"}),
        (DETAIL, "patch", "listings_partial_update", {"200", "400", "403", "404", "409", "422"}),
        (DETAIL, "delete", "listings_delete", {"204", "401", "403", "404"}),
        (f"{DETAIL}publish/", "post", "listings_publish", {"200", "403", "404", "409"}),
        (f"{DETAIL}cancel-publication/", "post", "listings_cancel_publication", {"200", "409"}),
        (f"{DETAIL}sold/", "post", "listings_sold", {"200", "409"}),
        (f"{DETAIL}archive/", "post", "listings_archive", {"200", "409"}),
        ("/api/v1/shops/{shop_id}/listings/", "get", "shops_listings_list", {"200", "404"}),
    ],
)
def test_each_endpoint_is_documented(schema, path, method, operation_id, statuses):
    documented = operation(schema, path, method)

    assert documented["operationId"] == operation_id
    assert documented["tags"] == ["Annonces"]
    assert documented["summary"]
    assert statuses <= set(documented["responses"])


@pytest.mark.parametrize("path", [f"{BASE}mine/", "/api/v1/shops/{shop_id}/listings/"])
def test_lists_are_cursor_pages(schema, path):
    page = body_of(schema, path, "get", "200")

    assert set(page["properties"]) == {"next", "previous", "results"}
    assert {"cursor", "limit"} <= {p["name"] for p in operation(schema, path, "get")["parameters"]}


def test_the_listing_shape_is_precise(schema):
    listing = body_of(schema, DETAIL, "get", "200")

    assert {"price", "publication_error", "photos", "shop", "status"} <= set(listing["required"])
    assert listing["properties"]["price"]["nullable"] is True
    assert listing["properties"]["publication_error"]["nullable"] is True


def test_the_transitions_take_no_body(schema):
    for action in ("publish", "cancel-publication", "sold", "archive"):
        assert "requestBody" not in operation(schema, f"{DETAIL}{action}/", "post")
