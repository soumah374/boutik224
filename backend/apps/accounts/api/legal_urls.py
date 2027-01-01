from django.urls import path

from .views import LegalVersionsView

urlpatterns = [path("", LegalVersionsView.as_view(), name="legal-versions")]
