from rest_framework.pagination import CursorPagination


class DefaultCursorPagination(CursorPagination):
    """Pagination par curseur : stable et légère (pas de COUNT), adaptée aux réseaux lents."""

    page_size = 20
    max_page_size = 100
    page_size_query_param = "limit"
    ordering = "-id"
