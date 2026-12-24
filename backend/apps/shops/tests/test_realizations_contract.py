"""Contrat OpenAPI de la galerie (BE-022) : ce que le client généré du frontend doit voir."""

from pathlib import Path

import yaml

SCHEMA = yaml.safe_load(
    (Path(__file__).resolve().parents[4] / "openapi" / "schema.yml").read_text()
)
LIST = "/api/v1/shops/{shop_id}/realizations/"


def ref(node: dict) -> dict:
    name = node["$ref"].rsplit("/", 1)[1]
    return SCHEMA["components"]["schemas"][name]


def test_the_gallery_list_is_documented_as_a_cursor_page():
    response = SCHEMA["paths"][LIST]["get"]["responses"]["200"]
    page = ref(response["content"]["application/json"]["schema"])
    assert {"next", "previous", "results"} <= set(page["properties"])


def test_every_field_of_a_realization_is_always_present():
    item = SCHEMA["components"]["schemas"]["Realization"]
    assert set(item["required"]) == {"id", "caption", "position", "images"}
    assert "listings" not in item.get("description", "")
