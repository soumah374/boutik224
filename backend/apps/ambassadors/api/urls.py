from django.urls import path

from . import views

urlpatterns = [
    path("referral/", views.ReferralView.as_view(), name="ambassadors-referral"),
    path(
        "me/registrations/<int:registration_id>/visits/",
        views.VisitView.as_view(),
        name="ambassadors-visits",
    ),
]
