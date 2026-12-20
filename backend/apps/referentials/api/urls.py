from django.urls import path

from .views import CategoryListView, CommuneListView, TradeListView

urlpatterns = [
    path("communes/", CommuneListView.as_view(), name="ref-communes"),
    path("categories/", CategoryListView.as_view(), name="ref-categories"),
    path("trades/", TradeListView.as_view(), name="ref-trades"),
]
