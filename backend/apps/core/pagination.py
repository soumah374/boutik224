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
