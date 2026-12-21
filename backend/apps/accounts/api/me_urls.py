from django.urls import path

from .views import ConsentsView, MeView

urlpatterns = [
    path("", MeView.as_view(), name="me"),
    path("consents/", ConsentsView.as_view(), name="me-consents"),
]
