"""Configuration JWT : clé dédiée, algorithme explicite, durées réglables, échec explicite."""

import importlib
import sys
from datetime import timedelta

import jwt
import pytest
from django.core.exceptions import ImproperlyConfigured
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts import tokens

GOOD_KEY = "prod-jwt-signing-key-0123456789abcdef0123"


def _import_prod(monkeypatch, **env):
    base = {
        "DJANGO_ALLOWED_HOSTS": "boutik224.example",
        "SMS_SENDER": "apps.core.sms_providers.InMemorySmsSender",
        "JWT_SIGNING_KEY": GOOD_KEY,
    }
    base.update(env)
    for name in (
        "JWT_SIGNING_KEY",
        "JWT_ACCESS_LIFETIME_SECONDS",
        "JWT_REFRESH_LIFETIME_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SMS_SENDER", "apps.sms_provider.Real")
    for name, value in base.items():
        if value is not None:
            monkeypatch.setenv(name, value)
    for module in ("config.settings.prod", "config.settings.base"):
        monkeypatch.delitem(sys.modules, module, raising=False)
    try:
        return importlib.import_module("config.settings.prod")
    finally:
        for module in ("config.settings.prod", "config.settings.base"):
            sys.modules.pop(module, None)


def test_signing_key_is_dedicated_and_algorithm_explicit(settings):
    jwt_settings = settings.SIMPLE_JWT
    assert jwt_settings["ALGORITHM"] == "HS256"
    assert jwt_settings["SIGNING_KEY"] != settings.SECRET_KEY
    assert jwt_settings["SIGNING_KEY"] != settings.OTP_HASH_KEY
    assert jwt_settings["SIGNING_KEY"] != settings.BLIND_INDEX_KEY
    assert len(jwt_settings["SIGNING_KEY"]) >= 32


def test_default_lifetimes(settings):
    assert settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"] == timedelta(minutes=15)
    assert settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"] == timedelta(days=30)


def test_lifetimes_come_from_the_environment(monkeypatch):
    prod = _import_prod(
        monkeypatch, JWT_ACCESS_LIFETIME_SECONDS="60", JWT_REFRESH_LIFETIME_SECONDS="3600"
    )
    assert prod.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"] == timedelta(seconds=60)
    assert prod.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"] == timedelta(hours=1)
    assert prod.SIMPLE_JWT["SIGNING_KEY"] == GOOD_KEY


def test_prod_requires_a_signing_key(monkeypatch):
    with pytest.raises(ImproperlyConfigured):
        _import_prod(monkeypatch, JWT_SIGNING_KEY=None)


def test_short_signing_key_is_refused_at_startup(settings):
    settings.SIMPLE_JWT = {**settings.SIMPLE_JWT, "SIGNING_KEY": "trop-court"}
    with pytest.raises(ImproperlyConfigured):
        tokens.check_configuration()


def test_signing_key_equal_to_secret_key_is_refused_at_startup(settings):
    settings.SIMPLE_JWT = {**settings.SIMPLE_JWT, "SIGNING_KEY": settings.SECRET_KEY * 3}
    settings.SECRET_KEY = settings.SECRET_KEY * 3
    with pytest.raises(ImproperlyConfigured):
        tokens.check_configuration()


def test_wrong_algorithm_is_refused_at_startup(settings):
    settings.SIMPLE_JWT = {**settings.SIMPLE_JWT, "ALGORITHM": "none"}
    with pytest.raises(ImproperlyConfigured):
        tokens.check_configuration()


def test_test_configuration_is_valid():
    tokens.check_configuration()


def test_token_signed_with_django_secret_key_is_rejected(settings):
    forged = jwt.encode(
        {"token_type": "access", "exp": 4102444800, "jti": "x", "user_id": 1},
        settings.SECRET_KEY,
        algorithm="HS256",
    )
    with pytest.raises(TokenError):
        AccessToken(forged)


def test_unsigned_token_is_rejected():
    forged = jwt.encode(
        {"token_type": "access", "exp": 4102444800, "jti": "x", "user_id": 1},
        None,
        algorithm="none",
    )
    with pytest.raises(TokenError):
        AccessToken(forged)
