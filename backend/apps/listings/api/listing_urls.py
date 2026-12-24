from django.urls import path

from . import listing_views as views

urlpatterns = [
    path("", views.ListingCreateView.as_view(), name="listings-create"),
    path("<int:listing_id>/", views.ListingDetailView.as_view(), name="listings-detail"),
    path("<int:listing_id>/publish/", views.ListingPublishView.as_view(), name="listings-publish"),
]
