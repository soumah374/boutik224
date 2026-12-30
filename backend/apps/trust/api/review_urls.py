from django.urls import path

from .review_views import ReviewCreateView

urlpatterns = [path("", ReviewCreateView.as_view(), name="reviews")]
