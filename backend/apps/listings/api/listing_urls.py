from django.urls import path

from . import listing_views as views

urlpatterns = [
    path("", views.ListingCreateView.as_view(), name="listings-create"),
    path("mine/", views.MyListingsView.as_view(), name="listings-mine"),
    path("<int:listing_id>/", views.ListingDetailView.as_view(), name="listings-detail"),
    path("<int:listing_id>/publish/", views.ListingPublishView.as_view(), name="listings-publish"),
    path(
        "<int:listing_id>/cancel-publication/",
        views.ListingCancelPublicationView.as_view(),
        name="listings-cancel-publication",
    ),
    path("<int:listing_id>/sold/", views.ListingSoldView.as_view(), name="listings-sold"),
    path("<int:listing_id>/archive/", views.ListingArchiveView.as_view(), name="listings-archive"),
]
