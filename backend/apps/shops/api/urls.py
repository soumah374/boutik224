from django.urls import path

from .audience_views import ShopInteractionView, ShopStatsView
from .qr_views import ShopQrPngView, ShopQrRotateView, ShopQrSvgView, ShopQrView
from .realization_views import (
    ShopRealizationDetailView,
    ShopRealizationListView,
    ShopRealizationOrderView,
)
from .views import (
    MyShopView,
    ShopActivateView,
    ShopCreateView,
    ShopDetailView,
    ShopPhotoCreateView,
    ShopPhotoDeleteView,
    ShopPhotoOrderView,
)

urlpatterns = [
    path("", ShopCreateView.as_view(), name="shops-create"),
    path("mine/", MyShopView.as_view(), name="shops-mine"),
    path("<int:shop_id>/", ShopDetailView.as_view(), name="shops-detail"),
    path(
        "<int:shop_id>/realizations/",
        ShopRealizationListView.as_view(),
        name="shops-realizations",
    ),
    path(
        "<int:shop_id>/realizations/order/",
        ShopRealizationOrderView.as_view(),
        name="shops-realizations-order",
    ),
    path(
        "<int:shop_id>/realizations/<int:realization_id>/",
        ShopRealizationDetailView.as_view(),
        name="shops-realization",
    ),
    path("<int:shop_id>/interactions/", ShopInteractionView.as_view(), name="shops-interactions"),
    path("<int:shop_id>/stats/", ShopStatsView.as_view(), name="shops-stats"),
    path("<int:shop_id>/activate/", ShopActivateView.as_view(), name="shops-activate"),
    path("<int:shop_id>/qr/", ShopQrView.as_view(), name="shops-qr"),
    path("<int:shop_id>/qr/rotate/", ShopQrRotateView.as_view(), name="shops-qr-rotate"),
    path("<int:shop_id>/qr/image.png", ShopQrPngView.as_view(), name="shops-qr-png"),
    path("<int:shop_id>/qr/image.svg", ShopQrSvgView.as_view(), name="shops-qr-svg"),
    path("<int:shop_id>/photos/", ShopPhotoCreateView.as_view(), name="shops-photos"),
    path("<int:shop_id>/photos/order/", ShopPhotoOrderView.as_view(), name="shops-photos-order"),
    path("<int:shop_id>/photos/<int:photo_id>/", ShopPhotoDeleteView.as_view(), name="shops-photo"),
]
