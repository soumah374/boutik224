from __future__ import annotations

from typing import Any, cast

from django.contrib import admin, messages
from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpRequest

from apps.accounts.models import User
from apps.core.exceptions import DomainError

from . import services
from .models import PaymentAnomaly, PaymentOrder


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


class RefundFilter(admin.SimpleListFilter):
    title = "remboursement"
    parameter_name = "refund"

    def lookups(self, request: HttpRequest, model_admin: Any) -> list[tuple[str, str]]:
        return [("due", "À rembourser")]

    def queryset(
        self, request: HttpRequest, queryset: QuerySet[PaymentOrder]
    ) -> QuerySet[PaymentOrder]:
        if self.value() != "due":
            return queryset
        return queryset.filter(status=PaymentOrder.Status.PAID, refund_due_at__isnull=False)


@admin.register(PaymentOrder)
class PaymentOrderAdmin(admin.ModelAdmin):
    """Commandes en lecture seule (BE-048) : filtre « à rembourser » et action qui constate le
    remboursement. L'acheteur n'est désigné que par son identifiant (aucun numéro affiché)."""

    list_display = (
        "id",
        "status",
        "operator",
        "amount",
        "provider_reference",
        "buyer_id",
        "paid_at",
        "refund_due_at",
    )
    list_filter = (RefundFilter, "status", "operator")
    search_fields = ("provider_reference", "receipt_number")
    fields = readonly_fields = (
        "id",
        "status",
        "product",
        "target_id",
        "commune",
        "amount",
        "duration_days",
        "operator",
        "provider_reference",
        "receipt_number",
        "buyer_id",
        "created_at",
        "paid_at",
        "paid_late",
        "activation_deadline",
        "refund_due_at",
        "status_changed_at",
    )
    actions = ["mark_refunded"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def save_model(self, request: HttpRequest, obj: Any, form: Any, change: bool) -> None:
        """Rien à saisir : enregistrer la fiche écraserait un état changé entre-temps."""

    @admin.action(
        description="Marquer remboursée (remboursement fait chez l'opérateur)",
        permissions=["change"],
    )
    def mark_refunded(self, request: HttpRequest, queryset: QuerySet[PaymentOrder]) -> None:
        done, refused = 0, set()
        for order in queryset:
            try:
                with transaction.atomic():
                    services.mark_refunded(cast(User, request.user), order.pk)
                    if order.status != PaymentOrder.Status.REFUNDED:
                        self.log_change(request, order, "Marquée remboursée.")
                        done += 1
            except DomainError as error:
                refused.add(error.message)
        self.message_user(request, f"{done} commande(s) marquée(s).", messages.SUCCESS)
        for message in refused:
            self.message_user(request, message, messages.ERROR)
