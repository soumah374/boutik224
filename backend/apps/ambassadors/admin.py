"""Back-office provisoire des ambassadeurs (l'API viendra en BE-067).

Toute écriture passe par `services.py` ; un refus métier s'affiche en message, jamais en 500.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from django import forms
from django.contrib import admin, messages
from django.db import transaction
from django.db.models import Model, QuerySet
from django.http import HttpRequest

from apps.accounts.models import User
from apps.core.exceptions import DomainError

from . import services
from .models import AmbassadorProfile, Commission, CommissionRate, FieldVisit, Registration


def _actor(request: HttpRequest) -> User:
    return cast(User, request.user)


def _run(
    modeladmin: admin.ModelAdmin,
    request: HttpRequest,
    queryset: QuerySet[Any],
    operation: Callable[[User, Any], object],
    trace: str,
) -> None:
    """Exécute l'action ligne par ligne ; l'historique de l'admin garde son auteur."""
    done, refused = 0, set()
    for item in queryset:
        try:
            with transaction.atomic():
                operation(_actor(request), item)
                modeladmin.log_change(request, item, trace)
            done += 1
        except DomainError as error:
            refused.add(error.message)
    modeladmin.message_user(request, f"{done} ligne(s) traitée(s).", messages.SUCCESS)
    for message in refused:
        modeladmin.message_user(request, message, messages.ERROR)


class _ReadOnlyAdmin(admin.ModelAdmin):
    """Pièces gardées : ni ajout, ni saisie, ni suppression ; seules les actions les changent."""

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False

    def get_readonly_fields(self, request: HttpRequest, obj: Model | None = None) -> list[str]:
        return [field.name for field in self.model._meta.fields]


class ProfileForm(forms.ModelForm):
    class Meta:
        model = AmbassadorProfile
        fields = ("user",)

    def clean_user(self) -> User:
        user: User = self.cleaned_data["user"]
        # Même règle que `services.grant_ambassador`, affichée dans le formulaire.
        if not services.is_eligible(user):
            raise forms.ValidationError("Ce compte ne peut pas devenir ambassadeur.")
        return user


@admin.register(AmbassadorProfile)
class AmbassadorProfileAdmin(admin.ModelAdmin):
    list_display = ("id", "code", "user_id", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("code",)
    raw_id_fields = ("user",)
    actions = ["enable", "disable"]

    def get_form(
        self, request: HttpRequest, obj: Any = None, change: bool = False, **kwargs: Any
    ) -> Any:
        if obj is None:
            kwargs["form"] = ProfileForm
        return super().get_form(request, obj, change, **kwargs)

    def get_readonly_fields(
        self, request: HttpRequest, obj: AmbassadorProfile | None = None
    ) -> list[str]:
        return [] if obj is None else ["user", "code", "is_active", "created_at"]

    def has_add_permission(self, request: HttpRequest) -> bool:
        return super().has_add_permission(request) and services.is_admin(_actor(request))

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def save_model(
        self, request: HttpRequest, obj: AmbassadorProfile, form: Any, change: bool
    ) -> None:
        if not change:
            profile = services.grant_ambassador(_actor(request), obj.user)
            obj.pk, obj.code = profile.pk, profile.code

    @admin.action(description="Activer le code", permissions=["change"])
    def enable(self, request: HttpRequest, queryset: QuerySet[AmbassadorProfile]) -> None:
        _run(
            self,
            request,
            queryset,
            lambda a, p: services.set_ambassador_active(a, p.pk, True),
            "Activer le code",
        )

    @admin.action(description="Désactiver le code", permissions=["change"])
    def disable(self, request: HttpRequest, queryset: QuerySet[AmbassadorProfile]) -> None:
        _run(
            self,
            request,
            queryset,
            lambda a, p: services.set_ambassador_active(a, p.pk, False),
            "Désactiver le code",
        )


@admin.register(Registration)
class RegistrationAdmin(_ReadOnlyAdmin):
    list_display = ("id", "ambassador", "shop_id", "attached_at")
    search_fields = ("ambassador__code",)
    actions = ["verify", "revoke_verification"]

    @admin.action(description="Enregistrer une visite (vérifié terrain)", permissions=["change"])
    def verify(self, request: HttpRequest, queryset: QuerySet[Registration]) -> None:
        _run(
            self,
            request,
            queryset,
            lambda a, r: services.record_field_visit(a, r.shop_id),
            "Enregistrer une visite (vérifié terrain)",
        )

    @admin.action(description="Retirer « vérifié terrain »", permissions=["change"])
    def revoke_verification(self, request: HttpRequest, queryset: QuerySet[Registration]) -> None:
        _run(
            self,
            request,
            queryset,
            lambda a, r: services.revoke_field_verification(a, r.shop_id),
            "Retirer « vérifié terrain »",
        )


@admin.register(FieldVisit)
class FieldVisitAdmin(_ReadOnlyAdmin):
    list_display = ("id", "shop_id", "visitor_id", "visited_at")


@admin.register(Commission)
class CommissionAdmin(_ReadOnlyAdmin):
    list_display = ("id", "registration", "status", "amount", "earned_at", "paid_at")
    list_filter = ("status",)
    actions = ["mark_paid", "cancel", "set_amount"]

    @admin.action(description="Marquer payée (versement hors plateforme)", permissions=["change"])
    def mark_paid(self, request: HttpRequest, queryset: QuerySet[Commission]) -> None:
        _run(
            self,
            request,
            queryset,
            lambda a, c: services.mark_commission_paid(a, c.pk),
            "Marquer payée (versement hors plateforme)",
        )

    @admin.action(description="Annuler", permissions=["change"])
    def cancel(self, request: HttpRequest, queryset: QuerySet[Commission]) -> None:
        _run(
            self,
            request,
            queryset,
            lambda a, c: services.cancel_commission(a, c.pk),
            "Annuler",
        )

    @admin.action(description="Poser le montant d'après le barème", permissions=["change"])
    def set_amount(self, request: HttpRequest, queryset: QuerySet[Commission]) -> None:
        _run(
            self,
            request,
            queryset,
            lambda a, c: services.price_commission(a, c.pk),
            "Poser le montant d'après le barème",
        )


@admin.register(CommissionRate)
class CommissionRateAdmin(admin.ModelAdmin):
    """Barème daté : on ajoute une ligne, on ne réécrit pas l'historique."""

    list_display = ("amount", "effective_from", "created_at")
    fields = ("amount", "effective_from")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return super().has_add_permission(request) and services.can_set_rates(_actor(request))

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def save_model(
        self, request: HttpRequest, obj: CommissionRate, form: Any, change: bool
    ) -> None:
        rate = services.create_commission_rate(
            _actor(request), amount=obj.amount, effective_from=obj.effective_from
        )
        obj.pk = rate.pk
