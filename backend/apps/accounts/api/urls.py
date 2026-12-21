from django.urls import path

from .views import OtpRequestView, OtpVerifyView

urlpatterns = [
    path("otp/", OtpRequestView.as_view(), name="auth-otp-request"),
    path("verify/", OtpVerifyView.as_view(), name="auth-otp-verify"),
]
