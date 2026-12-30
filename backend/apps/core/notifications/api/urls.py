from django.urls import path

from .views import PushTokenView

urlpatterns = [path("", PushTokenView.as_view(), name="me-push-token")]
