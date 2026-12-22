from __future__ import annotations

import uuid
from typing import Any, cast

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm as DjangoUserChangeForm
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import URLPattern, path, reverse
from django.views.decorators.debug import sensitive_variables

from apps.core.crypto import blind_index
from apps.core.exceptions import DomainError, RateLimitedError

from . import services
from .errors import OtpUnavailableError
from .models import AdminOtpIssue, User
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


# ------------------------------------------------- code généré par le personnel (BE-014-b)
_SUBMISSION_SALT = "accounts.admin_otp.submission"


def _new_submission_token() -> str:
    """Identifiant à usage unique, signé et daté : un formulaire ancien ne génère plus rien."""
    return signing.dumps(str(uuid.uuid4()), salt=_SUBMISSION_SALT)


class GenerateOtpForm(forms.Form):
    phone = forms.CharField(
        label="Numéro de téléphone",
        max_length=32,
        widget=forms.TextInput(attrs={"inputmode": "tel", "autocomplete": "off"}),
    )
    reason = forms.CharField(
        label="Motif",
        max_length=AdminOtpIssue.REASON_MAX_LENGTH,
        help_text="Conservé dans le journal. N'y saisissez ni nom ni numéro.",
    )
    submission_id = forms.CharField(widget=forms.HiddenInput, initial=_new_submission_token)

    def clean_submission_id(self) -> uuid.UUID:
        # La réservation du formulaire dure aussi longtemps que le jeton reste accepté.
        try:
            value = signing.loads(
                self.cleaned_data["submission_id"],
                salt=_SUBMISSION_SALT,
                max_age=services.ADMIN_FORM_CLAIM_SECONDS,
            )
        except signing.BadSignature:
            raise ValidationError("Ce formulaire a expiré.") from None
        return uuid.UUID(value)

    def clean_phone(self) -> str:
        return normalize_phone(self.cleaned_data["phone"])


def _generation_error_message(error: DomainError) -> str:
    if isinstance(error, RateLimitedError):
        minutes = -(-error.retry_after // 60)
        return f"Trop de codes générés. Réessayez dans {minutes} min."
    if isinstance(error, OtpUnavailableError):
        return "Génération momentanément impossible. Réessayez dans quelques instants."
    return error.message


@admin.register(AdminOtpIssue)
class AdminOtpIssueAdmin(admin.ModelAdmin):
    """Journal des codes générés (lecture seule) et écran de génération.

    Le code en clair n'existe que dans la réponse du POST de génération : ni message Django, ni
    session, ni redirection, ni journal. `admin_view` impose le compte staff, le jeton CSRF et
    `Cache-Control: no-store`.
    """

    list_display = (
        "created_at",
        "actor_label",
        "recipient_hint",
        "account_id",
        "outcome",
        "reason",
    )
    list_filter = ("outcome",)
    list_select_related = ("actor",)
    # Placeholder : la recherche réelle passe par l'empreinte (get_search_results).
    search_fields = ("recipient_hash",)
    search_help_text = "Numéro de téléphone complet (recherche exacte)."

    @admin.display(description="Membre")
    def actor_label(self, obj: AdminOtpIssue) -> str:
        return f"#{obj.actor_id} {obj.actor}"

    def get_search_results(
        self, request: HttpRequest, queryset: QuerySet[AdminOtpIssue], search_term: str
    ) -> tuple[QuerySet[AdminOtpIssue], bool]:
        term = search_term.strip()
        if not term:
            return queryset, False
        try:
            fingerprint = blind_index(normalize_phone(term))
        except ValidationError:
            return queryset.none(), False
        return queryset.filter(recipient_hash=fingerprint), False

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return False

    def get_urls(self) -> list[URLPattern]:
        generate = path(
            "generate/",
            self.admin_site.admin_view(self.generate_view),
            name="accounts_adminotpissue_generate",
        )
        return [generate, *super().get_urls()]

    def changelist_view(
        self, request: HttpRequest, extra_context: dict[str, Any] | None = None
    ) -> HttpResponse:
        context = {
            **(extra_context or {}),
            "can_generate_otp": services.can_issue_admin_otp(cast(User, request.user)),
        }
        return super().changelist_view(request, context)

    @sensitive_variables("issued")
    def generate_view(self, request: HttpRequest) -> HttpResponse:
        actor = cast(User, request.user)
        if not services.can_issue_admin_otp(actor):
            raise PermissionDenied
        form = GenerateOtpForm(request.POST if request.method == "POST" else None)
        issued = None
        if request.method == "POST" and form.is_valid():
            data = form.cleaned_data
            try:
                if not services.claim_admin_form(data["submission_id"]):
                    self.message_user(
                        request,
                        "Ce formulaire a déjà été envoyé : le code n'est pas affiché à nouveau.",
                        messages.WARNING,
                    )
                    return HttpResponseRedirect(reverse("admin:accounts_adminotpissue_generate"))
                issued = services.issue_admin_otp(actor, data["phone"], data["reason"])
            except DomainError as error:
                self.message_user(request, _generation_error_message(error), messages.ERROR)
                # Nouveau formulaire (nouvel identifiant de soumission), saisie conservée.
                form = GenerateOtpForm(initial={"phone": data["phone"], "reason": data["reason"]})
        elif form.is_bound and "submission_id" in form.errors:
            self.message_user(
                request,
                "Ce formulaire a expiré : vérifiez la saisie et validez à nouveau.",
                messages.ERROR,
            )
            kept = {name: request.POST.get(name, "") for name in ("phone", "reason")}
            form = GenerateOtpForm(initial=kept)
        context = {
            **self.admin_site.each_context(request),
            "title": "Générer un code de connexion",
            "form": form,
            "issued": issued,
        }
        return TemplateResponse(request, "admin/accounts/adminotpissue/generate.html", context)
