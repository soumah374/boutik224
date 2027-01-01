from django.urls import path

from .views import ConsentsView, LegalAcceptanceView, MeView

urlpatterns = [
    path("", MeView.as_view(), name="me"),
    path("consents/", ConsentsView.as_view(), name="me-consents"),
    path("legal-acceptances/", LegalAcceptanceView.as_view(), name="me-legal-acceptances"),
]
