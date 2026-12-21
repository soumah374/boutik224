from django.urls import path

from .views import OtpRequestView

urlpatterns = [
    path("otp/", OtpRequestView.as_view(), name="auth-otp-request"),
]
