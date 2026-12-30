from __future__ import annotations

from typing import Any

from django.contrib import admin
from django.http import HttpRequest

from .models import PaymentAnomaly


@admin.register(PaymentAnomaly)
class PaymentAnomalyAdmin(admin.ModelAdmin):
    """Confirmations refusées, à rapprocher à la main ; lecture seule."""

    list_display = ("created_at", "order_id", "kind", "provider_reference", "amount")
    list_filter = ("kind", "order__operator")
    date_hierarchy = "created_at"
    fields = readonly_fields = ("created_at", "order_id", "kind", "provider_reference", "amount")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False
