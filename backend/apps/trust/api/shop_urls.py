"""Transactions d'une vitrine, servies par `trust` sous `/api/v1/shops/`."""

from django.urls import path

from .review_views import ShopReviewListView, ShopReviewReplyView
from .views import ShopTransactionConfirmView, ShopTransactionListView

urlpatterns = [
    path(
        "<int:shop_id>/transactions/", ShopTransactionListView.as_view(), name="shops-transactions"
    ),
    path(
        "<int:shop_id>/transactions/<int:transaction_id>/confirm/",
        ShopTransactionConfirmView.as_view(),
        name="shops-transaction-confirm",
    ),
    path("<int:shop_id>/reviews/", ShopReviewListView.as_view(), name="shops-reviews"),
    path(
        "<int:shop_id>/reviews/<int:review_id>/reply/",
        ShopReviewReplyView.as_view(),
        name="shops-review-reply",
    ),
]
