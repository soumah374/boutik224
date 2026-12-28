"""Lectures des transactions."""

from django.db.models import QuerySet

from .models import Transaction


def transactions_of_client(client_id: int) -> QuerySet[Transaction]:
    return Transaction.objects.filter(client_id=client_id)


def transactions_of_shop(shop_id: int) -> QuerySet[Transaction]:
    return Transaction.objects.filter(shop_id=shop_id)
