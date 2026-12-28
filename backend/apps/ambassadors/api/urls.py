from django.urls import path

from . import views

urlpatterns = [
    path("referral/", views.ReferralView.as_view(), name="ambassadors-referral"),
]
