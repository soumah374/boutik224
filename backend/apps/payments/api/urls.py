from django.urls import path

from . import tariff_views, views

urlpatterns = [
    path("tariffs/", tariff_views.BoostPriceView.as_view(), name="payment-tariffs"),
    path("orders/", views.OrderListView.as_view(), name="payment-orders"),
    path("orders/<int:order_id>/", views.OrderDetailView.as_view(), name="payment-order-detail"),
    path("orders/<int:order_id>/pay/", views.OrderPayView.as_view(), name="payment-order-pay"),
    path(
        "orders/<int:order_id>/receipt/",
        views.OrderReceiptView.as_view(),
        name="payment-order-receipt",
    ),
    path(
        "webhooks/<slug:operator>/<slug:reference>/",
        views.WebhookView.as_view(),
        name="payment-webhook",
    ),
]
