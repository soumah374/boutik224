from django.urls import path

from .views import (
    MyShopView,
    ShopActivateView,
    ShopCreateView,
    ShopDetailView,
    ShopPhotoCreateView,
    ShopPhotoDeleteView,
)

urlpatterns = [
    path("", ShopCreateView.as_view(), name="shops-create"),
    path("mine/", MyShopView.as_view(), name="shops-mine"),
    path("<int:shop_id>/", ShopDetailView.as_view(), name="shops-detail"),
    path("<int:shop_id>/activate/", ShopActivateView.as_view(), name="shops-activate"),
    path("<int:shop_id>/photos/", ShopPhotoCreateView.as_view(), name="shops-photos"),
    path("<int:shop_id>/photos/<int:photo_id>/", ShopPhotoDeleteView.as_view(), name="shops-photo"),
]
