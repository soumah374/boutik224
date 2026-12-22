"""Garde sur le préfixe /api/v1 (BE-003-a, M-4) : toute route d'API vit sous /api/v1/."""

from django.urls import URLPattern, URLResolver, get_resolver

# Routes volontairement hors /api/v1 : administration, sondes, métriques, docs OpenAPI,
# liens publics courts (/s/, /q/ : servis sur le domaine racine, scannés depuis des QR codes).
ALLOWED_PREFIXES = (
    "api/v1/",
    "api/schema/",
    "api/docs/",
    "api/redoc/",
    "admin/",
    "health/",
    "metrics",
    "s/",
    "q/",
)


def _routes(patterns, prefix=""):
    for entry in patterns:
        if isinstance(entry, URLResolver):
            yield from _routes(entry.url_patterns, prefix + str(entry.pattern))
        elif isinstance(entry, URLPattern):
            yield prefix + str(entry.pattern)


def test_every_route_is_under_an_allowed_prefix():
    offenders = [
        route
        for route in _routes(get_resolver().url_patterns)
        if route and not route.startswith(ALLOWED_PREFIXES)
    ]
    assert offenders == []


def test_there_are_routes_under_api_v1():
    routes = list(_routes(get_resolver().url_patterns))
    assert sum(r.startswith("api/v1/") for r in routes) >= 10


def test_no_unversioned_api_route_exists():
    routes = list(_routes(get_resolver().url_patterns))
    unversioned = [
        r for r in routes if r.startswith("api/") and not r.startswith(ALLOWED_PREFIXES[:4])
    ]
    assert unversioned == []
