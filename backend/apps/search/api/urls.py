from django.urls import path

from . import shop_views, views

urlpatterns = [
    path("", views.SearchView.as_view(), name="search"),
    path("shops/", shop_views.ShopSearchView.as_view(), name="search-shops"),
]
