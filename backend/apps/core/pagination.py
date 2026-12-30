from typing import Any

from django.core.exceptions import ValidationError
from django.db import DataError
from rest_framework.exceptions import NotFound
from rest_framework.pagination import CursorPagination
from rest_framework.request import Request
from rest_framework.views import APIView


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

    def paginate_queryset(
        self, queryset: Any, request: Request, view: APIView | None = None
    ) -> list[Any] | None:
        """DRF refuse un curseur illisible, pas une position inutilisable (« abc » pour un
        identifiant), qui n'échoue qu'à la requête SQL : même 404, jamais une 500."""
        try:
            return super().paginate_queryset(queryset, request, view)
        except (ValueError, TypeError, OverflowError, ValidationError, DataError):
            if self.cursor_query_param not in request.query_params:
                raise  # sans curseur, l'erreur ne vient pas du client
            if self._cursor_is_usable(queryset, request, view):
                raise  # curseur valable : l'erreur est la nôtre
            raise NotFound(self.invalid_cursor_message) from None

    def _cursor_is_usable(self, queryset: Any, request: Request, view: Any) -> bool:
        """Le curseur se lit et sa position convient au champ de tri."""
        try:
            cursor = self.decode_cursor(request)
            if cursor is not None and cursor.position is not None:
                name = self.get_ordering(request, queryset, view)[0].lstrip("-")
                computed = queryset.query.annotations.get(name)
                field = computed.output_field if computed else queryset.model._meta.get_field(name)
                field.run_validators(field.to_python(cursor.position))
        except (ValueError, TypeError, OverflowError, ValidationError, NotFound):
            return False
        return True

    def get_paginated_response_schema(self, schema: dict[str, Any]) -> dict[str, Any]:
        """Schéma de page avec des exemples de curseur plausibles (le défaut est faux)."""
        result = super().get_paginated_response_schema(schema)
        for name, cursor in (("next", "cD0yMDI2"), ("previous", "cj0xJnA9MjAyNg")):
            url = f"{self.schema_example_url}?cursor={cursor}"
            result["properties"][name]["example"] = url
        return result
