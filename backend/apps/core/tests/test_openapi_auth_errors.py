"""Contrat OpenAPI (BE-013-a) : codes 401 documentés sur toutes les opérations protégées,
exemple de la liste des appareils cohérent."""

import pytest
import yaml
from django.core.management import call_command

DEVICES = "/api/v1/auth/devices/"


@pytest.fixture(scope="module")
def schema(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("openapi401") / "schema.yml"
    call_command("spectacular", "--file", str(out))
    return yaml.safe_load(out.read_text())


def _operations(schema, *, protected: bool):
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            if not isinstance(operation, dict) or "responses" not in operation:
                continue
            is_public = {} in operation.get("security", [])
            if is_public != protected:
                yield f"{method} {path}", operation


def test_every_protected_operation_documents_both_401_codes(schema):
    bad = []
    for name, operation in _operations(schema, protected=True):
        content = operation["responses"].get("401", {}).get("content", {})
        examples = content.get("application/json", {}).get("examples", {})
        codes = {e["value"]["code"] for e in examples.values()}
        description = operation["responses"].get("401", {}).get("description", "")
        if codes != {"not_authenticated", "invalid_token"} or "token_not_valid" in description:
            bad.append(name)
    assert bad == []
    assert list(_operations(schema, protected=True))


def test_401_examples_follow_the_error_format(schema):
    operation = schema["paths"][DEVICES]["get"]
    examples = operation["responses"]["401"]["content"]["application/json"]["examples"]
    for example in examples.values():
        assert set(example["value"]) == {"code", "message", "details"}
    assert examples["invalid_token"]["value"]["code"] == "invalid_token"


def test_schema_never_mentions_token_not_valid(schema):
    assert "token_not_valid" not in yaml.safe_dump(schema)


def test_devices_examples_are_flat_pages_with_coherent_cursors(schema):
    content = schema["paths"][DEVICES]["get"]["responses"]["200"]["content"]
    examples = content["application/json"]["examples"]
    assert examples
    for example in examples.values():
        value = example["value"]
        assert set(value) == {"next", "previous", "results"}
        assert value["results"]
        assert all("results" not in item for item in value["results"])
        for cursor_url in (value["next"], value["previous"]):
            assert cursor_url.startswith("http://api.example.org/api/v1/auth/devices/?cursor=")
            assert '"' not in cursor_url


def test_paginated_component_examples_are_clean(schema):
    props = schema["components"]["schemas"]["PaginatedDeviceList"]["properties"]
    for name in ("next", "previous"):
        assert "/accounts/" not in props[name]["example"]
        assert '"' not in props[name]["example"]
