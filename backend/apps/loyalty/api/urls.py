"""Programme de fidélité, servi sous `/api/v1/shops/`."""

from django.urls import path

from .customer_views import CustomerListView
from .dashboard_views import DashboardView
from .reward_views import RewardListView, RewardUseView
from .views import LoyaltyProgramView

urlpatterns = [
    path("<int:shop_id>/loyalty-program/", LoyaltyProgramView.as_view(), name="shops-loyalty"),
    path("<int:shop_id>/dashboard/", DashboardView.as_view(), name="shops-dashboard"),
    path("<int:shop_id>/customers/", CustomerListView.as_view(), name="shops-customers"),
    path("<int:shop_id>/rewards/", RewardListView.as_view(), name="shops-rewards"),
    path(
        "<int:shop_id>/rewards/<int:reward_id>/use/",
        RewardUseView.as_view(),
        name="shops-reward-use",
    ),
]
