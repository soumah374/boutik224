from django.urls import path

from .views import (
    DeviceListView,
    DeviceRevokeView,
    LogoutView,
    OtpRequestView,
    OtpVerifyView,
    RefreshView,
)

urlpatterns = [
    path("otp/", OtpRequestView.as_view(), name="auth-otp-request"),
    path("verify/", OtpVerifyView.as_view(), name="auth-otp-verify"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("devices/", DeviceListView.as_view(), name="auth-devices"),
    path("devices/<str:device_id>/", DeviceRevokeView.as_view(), name="auth-device-revoke"),
]
