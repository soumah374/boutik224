"""Jeu de données des tests de la recherche de vitrines par nom (BE-076). Noms inventés."""

from typing import Any

from .helpers import shop

URL = "/api/v1/search/shops/"


def named(name: str, **fields: Any):
    """Vitrine en ligne portant ce nom."""
    return shop(name=name, **fields)


def search(client, **params: Any):
    return client.get(URL, params)


def names(client, **params: Any) -> list[str]:
    response = search(client, **params)
    assert response.status_code == 200, response.content
    return [item["name"] for item in response.json()["results"]]


def all_pages(client, **params: Any) -> list[str]:
    response = search(client, **params)
    found: list[str] = []
    while True:
        assert response.status_code == 200, response.content
        body = response.json()
        found += [item["name"] for item in body["results"]]
        if body["next"] is None:
            return found
        response = client.get(body["next"])
