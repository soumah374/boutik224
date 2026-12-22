from typing import Any

from rest_framework.pagination import CursorPagination


class DefaultCursorPagination(CursorPagination):
    """Pagination par curseur : stable et légère (pas de COUNT), adaptée aux réseaux lents.

    Contraintes : tout modèle paginé a un champ `id` unique et stable (tri `-id`) ; une vue dont
    le tri diffère déclare sa propre sous-classe. Taille par défaut 20, `?limit=` plafonné à 100
    (valeur invalide : 20) ; un curseur illisible donne un 404 `not_found`.
    Les listes bornées et mises en cache (référentiels, appareils d'un compte, sondes) restent
    volontairement non paginées (`pagination_class = None`).
    """

    page_size = 20
    max_page_size = 100
    page_size_query_param = "limit"
    ordering = "-id"
    # URL de base des exemples `next` / `previous` du schéma OpenAPI (à adapter par ressource).
    schema_example_url = "http://api.example.org/api/v1/items/"

    def get_paginated_response_schema(self, schema: dict[str, Any]) -> dict[str, Any]:
        """Schéma de page avec des exemples de curseur plausibles (le défaut est faux)."""
        result = super().get_paginated_response_schema(schema)
        for name, cursor in (("next", "cD0yMDI2"), ("previous", "cj0xJnA9MjAyNg")):
            url = f"{self.schema_example_url}?cursor={cursor}"
            result["properties"][name]["example"] = url
        return result
