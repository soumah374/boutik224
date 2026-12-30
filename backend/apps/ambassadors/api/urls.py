from django.urls import path

from . import views

urlpatterns = [
    path("referral/", views.ReferralView.as_view(), name="ambassadors-referral"),
    path("me/", views.MyProfileView.as_view(), name="ambassadors-me"),
    path(
        "me/registrations/",
        views.MyRegistrationsView.as_view(),
        name="ambassadors-registrations",
    ),
    path("me/commissions/", views.MyCommissionsView.as_view(), name="ambassadors-commissions"),
    path(
        "me/registrations/<int:registration_id>/visits/",
        views.VisitView.as_view(),
        name="ambassadors-visits",
    ),
]
