"""Options des connexions PostgreSQL de l'application."""

from typing import Any

# JIT coupé : sur les requêtes courtes de la recherche, la compilation coûte plus qu'elle ne
# rapporte (tri par distance : près d'une seconde au lieu de moins de 200 ms sur 100 000 annonces).
_SERVER_OPTIONS = "-c jit=off"


def connection_options(url_options: dict[str, Any], *, connect_timeout: int) -> dict[str, Any]:
    """Les options de `DATABASE_URL`, complétées par celles de l'application.

    Les `options` de l'URL viennent après : en cas de doublon, PostgreSQL retient la dernière."""
    server = " ".join(filter(None, (_SERVER_OPTIONS, url_options.get("options"))))
    return {**url_options, "options": server, "connect_timeout": connect_timeout}
