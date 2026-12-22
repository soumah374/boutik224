"""Contrat OpenAPI : validité du schéma, composant d'erreur, exposition des docs."""

import importlib
from pathlib import Path

import pytest
import yaml
from django.core.management import call_command
from django.test import Client, override_settings
from django.urls import clear_url_caches

REPO_SCHEMA = Path(__file__).resolve().parents[4] / "openapi" / "schema.yml"


@pytest.fixture(scope="module")
def schema(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("openapi") / "schema.yml"
    call_command("spectacular", "--validate", "--fail-on-warn", "--file", str(out))
    return yaml.safe_load(out.read_text())


def _reload_urls() -> None:
    import config.urls

    clear_url_caches()
    importlib.reload(config.urls)


@pytest.fixture
def reload_urls_after():
    yield
    _reload_urls()  # restaure l'URLconf selon les settings de test


@pytest.fixture
def prod_docs_flag(monkeypatch) -> bool:
    """Valeur de API_DOCS_ENABLED dans les vrais settings prod (sans secret réel)."""
    import sys

    monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "boutik224.example")
    monkeypatch.delitem(sys.modules, "config.settings.prod", raising=False)
    prod = importlib.import_module("config.settings.prod")
    flag = getattr(prod, "API_DOCS_ENABLED", True)  # absent = docs exposées (échec voulu)
    sys.modules.pop("config.settings.prod", None)
    return flag


def test_schema_generates_without_warning_and_is_valid(schema):
    assert schema["openapi"].startswith("3.")
    assert schema["info"]["title"] == "Boutik224 API"


def test_schema_declares_common_error_component(schema):
    error = schema["components"]["schemas"]["ErrorResponse"]
    assert set(error["required"]) == {"code", "message", "details"}
    assert set(error["properties"]) == {"code", "message", "details"}
    assert error["properties"]["details"]["type"] == "object"


def test_error_component_matches_handler_payload(schema):
    from apps.core.exceptions import error_payload

    props = schema["components"]["schemas"]["ErrorResponse"]["properties"]
    assert set(error_payload("x", "y")) == set(props)


def test_secured_operations_reference_error_component():
    from apps.core.api.schema_hooks import add_error_responses

    result = {
        "paths": {
            "/api/v1/x/": {
                "get": {"security": [{"jwtAuth": []}], "responses": {"200": {}}},
                "post": {"security": [{}], "responses": {"200": {}}},
            }
        }
    }
    out = add_error_responses(result, generator=None, request=None, public=True)
    get_resp = out["paths"]["/api/v1/x/"]["get"]["responses"]
    ref = "#/components/schemas/ErrorResponse"
    assert get_resp["401"]["content"]["application/json"]["schema"]["$ref"] == ref
    assert get_resp["403"]["content"]["application/json"]["schema"]["$ref"] == ref
    assert "401" not in out["paths"]["/api/v1/x/"]["post"]["responses"]


def test_committed_schema_is_up_to_date(schema):
    assert yaml.safe_load(REPO_SCHEMA.read_text()) == schema


@pytest.mark.parametrize("url", ["/api/docs/", "/api/schema/"])
def test_docs_available_with_dev_settings(url, reload_urls_after):
    with override_settings(API_DOCS_ENABLED=True):
        _reload_urls()
        assert Client().get(url).status_code == 200


@pytest.mark.parametrize("url", ["/api/docs/", "/api/schema/", "/api/docs", "/api/redoc/"])
def test_docs_return_404_with_prod_settings(url, prod_docs_flag, reload_urls_after):
    assert prod_docs_flag is False
    with override_settings(API_DOCS_ENABLED=prod_docs_flag):
        _reload_urls()
        assert Client().get(url).status_code == 404


def test_dev_settings_enable_docs_and_base_disables_by_default(monkeypatch):
    monkeypatch.setenv("DJANGO_SECRET_KEY", "x")
    monkeypatch.setenv("DATABASE_URL", "postgis://u:p@localhost/db")
    from config.settings import base, dev

    assert getattr(base, "API_DOCS_ENABLED", True) is False
    assert getattr(dev, "API_DOCS_ENABLED", False) is True


def test_every_non_probe_operation_documents_429_with_the_common_error(schema):
    missing = []
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            if not isinstance(operation, dict) or "responses" not in operation:
                continue
            ref = (
                operation["responses"]
                .get("429", {})
                .get("content", {})
                .get("application/json", {})
                .get("schema", {})
                .get("$ref")
            )
            if ref != "#/components/schemas/ErrorResponse":
                missing.append(f"{method} {path}")
    assert missing == []
