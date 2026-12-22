"""La production refuse une configuration S3 incomplète."""

import importlib
import sys

import pytest
from django.core.exceptions import ImproperlyConfigured

PROD_ENV = {
    "DJANGO_ALLOWED_HOSTS": "boutik224.example",
    "S3_BUCKET": "boutik224-media",
    "S3_REGION": "eu-west-3",
    "S3_ACCESS_KEY_ID": "AKIAEXAMPLEPROD",
    "S3_SECRET_ACCESS_KEY": "prod-secret-not-real",
    "MEDIA_PUBLIC_BASE_URL": "https://media.boutik224.example",
}


def import_prod(monkeypatch, **overrides):
    values = {**PROD_ENV, **overrides}
    for name in PROD_ENV:
        monkeypatch.delenv(name, raising=False)
    for name in ("S3_ENDPOINT_URL", "S3_PUBLIC_ENDPOINT_URL", "S3_ADDRESSING_STYLE"):
        monkeypatch.delenv(name, raising=False)
    for name, value in values.items():
        if value is not None:
            monkeypatch.setenv(name, value)
    for module in ("config.settings.prod", "config.settings.base"):
        monkeypatch.delitem(sys.modules, module, raising=False)
    try:
        return importlib.import_module("config.settings.prod")
    finally:
        for module in ("config.settings.prod", "config.settings.base"):
            sys.modules.pop(module, None)


def test_prod_accepts_a_complete_configuration(monkeypatch):
    prod = import_prod(monkeypatch)
    assert prod.S3_BUCKET == "boutik224-media"


@pytest.mark.parametrize(
    "missing",
    ["S3_BUCKET", "S3_REGION", "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY", "MEDIA_PUBLIC_BASE_URL"],
)
def test_prod_refuses_a_missing_value(monkeypatch, missing):
    with pytest.raises(ImproperlyConfigured, match=missing):
        import_prod(monkeypatch, **{missing: None})


def test_prod_requires_https_endpoints(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="MEDIA_PUBLIC_BASE_URL"):
        import_prod(monkeypatch, MEDIA_PUBLIC_BASE_URL="http://media.example")
    with pytest.raises(ImproperlyConfigured, match="S3_ENDPOINT_URL"):
        import_prod(monkeypatch, S3_ENDPOINT_URL="http://minio:9000")


def test_prod_refuses_development_credentials(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="S3_ACCESS_KEY_ID"):
        import_prod(monkeypatch, S3_ACCESS_KEY_ID="dev-only-insecure-minio")


def test_prod_refuses_the_development_secret_key(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="S3_SECRET_ACCESS_KEY"):
        import_prod(monkeypatch, S3_SECRET_ACCESS_KEY="dev-only-insecure-minio-secret")


def test_prod_refuses_an_unknown_addressing_style(monkeypatch):
    with pytest.raises(ImproperlyConfigured, match="S3_ADDRESSING_STYLE"):
        import_prod(monkeypatch, S3_ADDRESSING_STYLE="bogus")
    prod = import_prod(monkeypatch, S3_ADDRESSING_STYLE="virtual")
    assert prod.S3_ADDRESSING_STYLE == "virtual"
