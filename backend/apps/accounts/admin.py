from __future__ import annotations

from typing import Any

from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm as DjangoUserChangeForm
from django.core.exceptions import ValidationError
from django.db.models import QuerySet
from django.http import HttpRequest

from apps.core.crypto import blind_index

from .models import User
from .phone import mask_phone, normalize_phone


class UserCreationForm(forms.ModelForm):
    """Création back-office : mot de passe facultatif (connexion OTP pour le public)."""

    password1 = forms.CharField(label="Mot de passe", widget=forms.PasswordInput, required=False)
    password2 = forms.CharField(
        label="Confirmation du mot de passe", widget=forms.PasswordInput, required=False
    )

    class Meta:
        model = User
        fields = ("phone", "role", "language", "is_staff")

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        if cleaned.get("role") in User.STAFF_ROLES:
            cleaned["is_staff"] = True
        if cleaned.get("password1") != cleaned.get("password2"):
            self.add_error("password2", "Les deux mots de passe ne correspondent pas.")
        return cleaned

    def save(self, commit: bool = True) -> User:
        user = super().save(commit=False)
        password = self.cleaned_data.get("password1")
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        if commit:
            user.save()
        return user


class UserChangeForm(DjangoUserChangeForm):
    class Meta:
        model = User
        fields = "__all__"


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    form = UserChangeForm
    add_form = UserCreationForm
    ordering = ("-date_joined",)
    list_display = ("id", "masked_phone", "role", "is_phone_verified", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")
    # Placeholder : la recherche réelle passe par l'empreinte (get_search_results).
    search_fields = ("phone_hash",)
    search_help_text = "Numéro de téléphone complet (recherche exacte)."
    readonly_fields = (
        "phone_verified_at",
        "last_login",
        "date_joined",
        "marketing_consent",
        "marketing_consent_at",
        "anonymized_at",
    )
    fieldsets = (
        (None, {"fields": ("phone", "password")}),
        (
            "Profil",
            {"fields": ("full_name", "role", "language", "phone_verified_at")},
        ),
        (
            "Consentement et suppression",
            {"fields": ("marketing_consent", "marketing_consent_at", "anonymized_at")},
        ),
        (
            "Permissions",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Dates", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("phone", "role", "language", "is_staff", "password1", "password2"),
            },
        ),
    )

    def get_readonly_fields(self, request: HttpRequest, obj: User | None = None) -> tuple[str, ...]:
        fields = tuple(super().get_readonly_fields(request, obj))
        # Compte anonymisé : plus de numéro, et on ne le réactive pas depuis l'admin.
        if obj is not None and obj.is_anonymized:
            return (*fields, "phone", "is_active")
        return fields

    @admin.display(description="Téléphone")
    def masked_phone(self, obj: User) -> str:
        return mask_phone(obj.phone)

    @admin.display(description="Vérifié", boolean=True)
    def is_phone_verified(self, obj: User) -> bool:
        return obj.is_phone_verified

    def get_search_results(
        self, request: HttpRequest, queryset: QuerySet[User], search_term: str
    ) -> tuple[QuerySet[User], bool]:
        term = search_term.strip()
        if not term:
            return queryset, False
        try:
            fingerprint = blind_index(normalize_phone(term))
        except ValidationError:
            return queryset.none(), False
        return queryset.filter(phone_hash=fingerprint), False
