"""Lectures des transactions."""

from django.db.models import QuerySet

from .models import Dispute, Review, Transaction


def transactions_of_client(client_id: int) -> QuerySet[Transaction]:
    return Transaction.objects.filter(client_id=client_id).select_related("dispute", "review")


def transactions_of_shop(shop_id: int) -> QuerySet[Transaction]:
    return Transaction.objects.filter(shop_id=shop_id)


def open_disputes() -> QuerySet[Dispute]:
    """File de modération (BE-063), la plus ancienne d'abord."""
    return (
        Dispute.objects.filter(status=Dispute.Status.OPEN)
        .select_related("transaction")
        .order_by("pk")
    )


def published_reviews(shop_id: int) -> QuerySet[Review]:
    return Review.objects.filter(shop_id=shop_id, status=Review.Status.PUBLISHED)
