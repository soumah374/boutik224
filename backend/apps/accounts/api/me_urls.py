from django.urls import path

from .email_views import (
    EmailConfirmationView,
    EmailRemovalView,
    EmailStartView,
    EmailVerifyView,
)
from .views import ConsentsView, LegalAcceptanceView, MeView

urlpatterns = [
    path("", MeView.as_view(), name="me"),
    path("consents/", ConsentsView.as_view(), name="me-consents"),
    path("legal-acceptances/", LegalAcceptanceView.as_view(), name="me-legal-acceptances"),
    path("email/", EmailStartView.as_view(), name="me-email"),
    path("email/confirmation/", EmailConfirmationView.as_view(), name="me-email-confirmation"),
    path("email/verify/", EmailVerifyView.as_view(), name="me-email-verify"),
    path("email/removal/", EmailRemovalView.as_view(), name="me-email-removal"),
]
