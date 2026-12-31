from __future__ import annotations

import uuid
from typing import Any, cast

from django import forms
from django.contrib import admin, messages
from django.contrib.auth.admin import GroupAdmin as BaseGroupAdmin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.forms import UserChangeForm as DjangoUserChangeForm
from django.contrib.auth.models import Group
from django.core import signing
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpRequest, HttpResponse, HttpResponseRedirect
from django.template.response import TemplateResponse
from django.urls import URLPattern, path, reverse
from django.utils.html import format_html
from django.utils.safestring import SafeString
from django.views.decorators.debug import sensitive_variables

from apps.core import journal
from apps.core.crypto import blind_index
from apps.core.exceptions import DomainError, RateLimitedError

from . import services, team_services
from .errors import OtpUnavailableError
from .models import AdminOtpIssue, User
from .phone import mask_phone, normalize_phone

REASON_REQUIRED = "Le motif est obligatoire pour suspendre, réactiver ou changer un rôle interne."


def _reason_field() -> forms.CharField:
    return forms.CharField(
        label="Motif",
        max_length=journal.REASON_MAX_LENGTH,
        required=False,
        help_text="Conservé dans le journal. N'y saisissez ni nom ni numéro.",
    )


APPOINT_LATER = (
    "Enregistrez d'abord le compte avec son numéro : la personne se connecte une fois, "
    "puis vous la nommez dans l'équipe."
)


def _limit_roles(form: forms.ModelForm, *extra: str) -> None:
    """Un ambassadeur se nomme depuis son profil, pas depuis le compte."""
    field = form.fields.get("role")
    if isinstance(field, forms.ChoiceField):
        offered = {*team_services.PUBLIC_ROLES_SET_BY_HAND, *User.STAFF_ROLES, *extra}
        field.choices = [(value, label) for value, label in User.Role.choices if value in offered]


# Rôle affiché à l'ouverture de la fiche, renvoyé avec le formulaire (BE-068).
DISPLAYED_ROLE = "displayed_role"
ROLE_CHANGED_MEANWHILE = (
    "Le rôle de ce compte a changé depuis l'ouverture de la fiche : il est maintenant "
    "« %(role)s ». Rien n'a été enregistré. Rechargez la fiche."
)


class _RoleSelect(forms.Select):
    """Liste des rôles, suivie en champ caché du rôle affiché."""

    displayed = ""

    def render(self, name: str, value: Any, attrs: Any = None, renderer: Any = None) -> SafeString:
        select = super().render(name, value, attrs, renderer)
        hidden = '{}<input type="hidden" name="{}" value="{}">'
        return format_html(hidden, select, DISPLAYED_ROLE, self.displayed)


class UserCreationForm(forms.ModelForm):
    """Création back-office : mot de passe facultatif (connexion OTP pour le public)."""

    password1 = forms.CharField(label="Mot de passe", widget=forms.PasswordInput, required=False)
    password2 = forms.CharField(
        label="Confirmation du mot de passe", widget=forms.PasswordInput, required=False
    )

    class Meta:
        model = User
        fields = ("phone", "role", "language")

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        _limit_roles(self)

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        # Même règle que l'API : un compte neuf n'a pas de numéro vérifié. Le tout premier
        # administrateur se crée avec `createsuperuser`.
        if cleaned.get("role") in User.STAFF_ROLES:
            self.add_error("role", APPOINT_LATER)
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
    team_reason = _reason_field()

    class Meta:
        model = User
        fields = "__all__"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        displayed = self.data.get(DISPLAYED_ROLE) if self.is_bound else self.instance.role
        # Le rôle affiché reste proposé, même si le compte en a changé depuis.
        _limit_roles(self, self.instance.role, displayed or "")
        field = self.fields.get("role")
        if isinstance(field, forms.ChoiceField):
            widget = _RoleSelect(choices=cast("list[tuple[str, str]]", field.choices))
            widget.displayed = displayed or ""
            field.widget = widget

    def _keep_untouched_role(self, cleaned: dict[str, Any]) -> None:
        """Le rôle ne change que si l'administrateur a modifié la valeur affichée. Sinon le rôle
        en base est gardé ; modifié entre-temps des deux côtés, l'enregistrement est refusé."""
        displayed = self.data.get(DISPLAYED_ROLE)
        posted = cleaned.get("role")
        current = self.instance.role
        if displayed is None or posted is None or posted == current:
            return
        if posted == displayed:
            cleaned["role"] = current
            self.changed_data.remove("role")
        elif displayed != current:
            label = User.Role(current).label
            self.add_error("role", ValidationError(ROLE_CHANGED_MEANWHILE, params={"role": label}))

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean() or {}
        self._keep_untouched_role(cleaned)
        role = cleaned.get("role", self.instance.role)
        role_changed = "role" in self.changed_data
        team = self.instance.is_staff or bool({role, self.instance.role} & set(User.STAFF_ROLES))
        needs_reason = "is_active" in self.changed_data or (role_changed and team)
        if needs_reason and not cleaned.get("team_reason", "").strip():
            self.add_error("team_reason", REASON_REQUIRED)
        appointed = role_changed and role in User.STAFF_ROLES and not self.instance.is_staff
        if appointed and "phone" in self.changed_data:  # le numéro vérifié est l'ancien
            self.add_error("role", APPOINT_LATER)
        if role_changed:  # cohérence demandée par le modèle ; l'écriture passe par le service
            self.instance.is_staff = role in User.STAFF_ROLES
            self.instance.is_superuser = self.instance.is_superuser and role == User.Role.ADMIN
        return cleaned


def _is_administrator(request: HttpRequest) -> bool:
    return team_services.is_administrator(cast(User, request.user))


_PROFILE_FIELDS = ("phone", "full_name", "language")
_RIGHTS_FIELDS = ("groups", "user_permissions")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """Écritures réservées aux administrateurs, par les services (BE-067) : mêmes règles que
    l'API, et journal. `is_staff` et `is_superuser` se déduisent du rôle ; aucune suppression."""

    form = UserChangeForm
    add_form = UserCreationForm
    ordering = ("-date_joined",)
    list_display = ("id", "masked_phone", "role", "is_phone_verified", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")
    # Placeholder : la recherche réelle passe par l'empreinte (get_search_results).
    search_fields = ("phone_hash",)
    search_help_text = "Numéro de téléphone complet (recherche exacte)."
    readonly_fields = (
        "is_staff",
        "is_superuser",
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
        ("Journal", {"fields": ("team_reason",)}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("phone", "role", "language", "password1", "password2"),
            },
        ),
    )

    def get_readonly_fields(self, request: HttpRequest, obj: User | None = None) -> tuple[str, ...]:
        fields = tuple(super().get_readonly_fields(request, obj))
        if obj is None:
            return fields
        # Compte anonymisé : plus de numéro, et on ne le réactive pas depuis l'admin.
        if obj.is_anonymized:
            return (*fields, "phone", "is_active", "role", *_RIGHTS_FIELDS)
        if obj.pk == request.user.pk:  # ni son rôle, ni sa suspension, ni ses droits
            return (*fields, "role", "is_active", *_RIGHTS_FIELDS)
        # Tel que chargé : la validation d'une nomination modifie l'instance avant le réaffichage.
        if not obj.__dict__.get("_loaded_in_team", team_services.is_team_account(obj)):
            return (*fields, *_RIGHTS_FIELDS)
        return fields

    def get_object(
        self, request: HttpRequest, object_id: str, from_field: str | None = None
    ) -> Any:
        found = super().get_object(request, object_id, from_field)
        if found is not None:
            found.__dict__["_loaded_in_team"] = team_services.is_team_account(found)
        return found

    def get_fieldsets(self, request: HttpRequest, obj: User | None = None) -> Any:
        fieldsets = super().get_fieldsets(request, obj)
        if obj is not None and not self.has_change_permission(request, obj):
            return [each for each in fieldsets if each[0] != "Journal"]
        return fieldsets

    def has_add_permission(self, request: HttpRequest) -> bool:
        return super().has_add_permission(request) and _is_administrator(request)

    def has_change_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        if obj is not None and obj.is_superuser and not cast(User, request.user).is_superuser:
            return False
        return super().has_change_permission(request, obj) and _is_administrator(request)

    def has_delete_permission(self, request: HttpRequest, obj: User | None = None) -> bool:
        return False  # un compte se suspend ou s'anonymise

    def changeform_view(
        self,
        request: HttpRequest,
        object_id: str | None = None,
        form_url: str = "",
        extra_context: dict[str, Any] | None = None,
    ) -> HttpResponse:
        try:
            return super().changeform_view(request, object_id, form_url, extra_context)
        except DomainError as error:  # toute l'écriture est annulée
            self.message_user(request, error.message, messages.ERROR)
            return HttpResponseRedirect(request.path)

    def save_model(self, request: HttpRequest, obj: User, form: Any, change: bool) -> None:
        actor = cast(User, request.user)
        reason = form.cleaned_data.get("team_reason", "")
        if not change:
            obj.save()
            team_services.record_account_write(
                actor, obj.pk, journal.Action.ACCOUNT_CREATED, details={"to": obj.role}
            )
            return
        before = User.objects.get(pk=obj.pk)
        changed = set(form.changed_data)
        if "is_active" in changed and obj.is_active:
            team_services.reactivate_account(actor, obj.pk, reason=reason)
        if "role" in changed:
            self._change_role(actor, before, obj.role, reason)
            obj.__dict__["_role_changed"] = True
            changed -= set(_RIGHTS_FIELDS)
        if "is_active" in changed and not obj.is_active:
            team_services.suspend_account(actor, obj.pk, reason=reason)
        edited = sorted(changed & {*_PROFILE_FIELDS, *_RIGHTS_FIELDS})
        if not edited:
            return
        saved = [name for name in edited if name in _PROFILE_FIELDS]
        if saved:
            obj.save(update_fields=saved)
        team_services.record_account_write(
            actor,
            obj.pk,
            journal.Action.ACCOUNT_EDITED,
            reason=reason,
            details={"fields": edited},
        )

    def _change_role(self, actor: User, before: User, role: str, reason: str) -> None:
        if role in User.STAFF_ROLES:
            team_services.set_team_role(actor, before.pk, role, reason=reason)
        elif team_services.is_team_account(before):
            team_services.remove_from_team(actor, before.pk, reason=reason)
        else:
            team_services.set_public_role(actor, before.pk, role, reason=reason)

    def save_related(self, request: HttpRequest, form: Any, formsets: Any, change: bool) -> None:
        # Un changement de rôle retire les droits : ceux du formulaire, anciens, ne reviennent pas.
        if not form.instance.__dict__.pop("_role_changed", False):
            super().save_related(request, form, formsets, change)

    def user_change_password(
        self, request: HttpRequest, id: str, form_url: str = ""
    ) -> HttpResponse:
        with transaction.atomic():
            response = super().user_change_password(request, id, form_url)
            if request.method == "POST" and response.status_code == 302:
                team_services.record_account_write(
                    cast(User, request.user), int(id), journal.Action.ACCOUNT_PASSWORD_SET
                )
        return response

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


admin.site.unregister(Group)


@admin.register(Group)
class TeamGroupAdmin(BaseGroupAdmin):
    """Les groupes donnent des droits : écritures réservées aux administrateurs (journalisées
    par l'historique de l'admin)."""

    def has_add_permission(self, request: HttpRequest) -> bool:
        return super().has_add_permission(request) and _is_administrator(request)

    def has_change_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return super().has_change_permission(request, obj) and _is_administrator(request)

    def has_delete_permission(self, request: HttpRequest, obj: Any = None) -> bool:
        return super().has_delete_permission(request, obj) and _is_administrator(request)
