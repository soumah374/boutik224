"""Programme de fidélité, servi sous `/api/v1/shops/`."""

from django.urls import path

from .views import LoyaltyProgramView

urlpatterns = [
    path("<int:shop_id>/loyalty-program/", LoyaltyProgramView.as_view(), name="shops-loyalty"),
]
