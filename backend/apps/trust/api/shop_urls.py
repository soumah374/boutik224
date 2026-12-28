"""Transactions d'une vitrine, servies par `trust` sous `/api/v1/shops/`."""

from django.urls import path

from .views import ShopTransactionListView

urlpatterns = [
    path(
        "<int:shop_id>/transactions/", ShopTransactionListView.as_view(), name="shops-transactions"
    ),
]
