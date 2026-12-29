from django.urls import path

from .views import TransactionDisputeView, TransactionListCreateView

urlpatterns = [
    path("", TransactionListCreateView.as_view(), name="transactions"),
    path(
        "<int:transaction_id>/dispute/",
        TransactionDisputeView.as_view(),
        name="transaction-dispute",
    ),
]
