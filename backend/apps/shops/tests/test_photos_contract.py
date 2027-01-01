"""BE-077 : ce que le schéma OpenAPI annonce au frontend pour les photos."""

from drf_spectacular.generators import SchemaGenerator


def schema() -> dict:
    return SchemaGenerator().get_schema(public=True)


def test_the_request_takes_a_media_id_and_no_key():
    body = schema()["components"]["schemas"]["PhotoCreateRequest"]

    assert list(body["properties"]) == ["media_id"]
    assert body["required"] == ["media_id"]


def test_a_photo_is_read_with_its_thumbnails_and_a_deprecated_key():
    photo = schema()["components"]["schemas"]["Photo"]

    assert set(photo["required"]) == {"id", "key", "images"}
    assert "Obsolète" in photo["properties"]["key"]["description"]


def test_the_photo_routes_document_their_errors():
    paths = schema()["paths"]
    base = "/api/v1/shops/{shop_id}/photos/"

    added = paths[base]["post"]["responses"]
    assert set(added) >= {"200", "201", "400", "401", "403", "404", "409", "422"}
    assert set(paths[f"{base}order/"]["put"]["responses"]) >= {"200", "400", "403", "409"}
