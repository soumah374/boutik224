"""Modèle utilisateur Boutik224.

Identité : le téléphone mobile guinéen (E.164, +224). Le numéro est chiffré au repos
(`phone`) ; `phone_hash` (HMAC-SHA256, clé distincte) sert à la recherche et garantit en base
qu'un numéro ne crée qu'un compte. Voir `apps/core/crypto.py` pour la gestion des clés.

Rôles : un seul rôle principal par compte (`role`). Cohérence avec les drapeaux Django :
- `moderator` et `admin` accèdent au back-office => `is_staff` doit être vrai ;
- `is_superuser` n'est permis qu'au rôle `admin` (créé par `create_superuser`).
Les autres rôles (client, pro, ambassador) ne sont jamais staff par défaut.
"""

from __future__ import annotations

import hmac
from datetime import datetime, timedelta
from typing import Any, ClassVar, Never

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Case, F, When
from django.utils import timezone
from django.utils.crypto import salted_hmac

from apps.core.crypto import blind_index

from .fields import EncryptedEmailField, EncryptedPhoneField
from .phone import PhoneNumberError, mask_phone, normalize_phone

# Plafond du délai de grâce au renouvellement de session (BE-013-b).
MAX_REFRESH_REUSE_GRACE_SECONDS = 60
PHONE_TAKEN_MESSAGE = "Un compte existe déjà avec ce numéro de téléphone."


def phone_taken_error() -> ValidationError:
    return ValidationError(PHONE_TAKEN_MESSAGE, code="phone_taken")


class UserQuerySet(models.QuerySet["User"]):
    """Les écritures en masse du numéro gardent l'empreinte et la vérification cohérentes."""

    def _guarded(self) -> bool:
        # Les modèles historiques des migrations (sans cet attribut) restent inchangés.
        return bool(getattr(self.model, "enforces_phone_integrity", False))

    def update(self, **kwargs: Any) -> int:
        if not self._guarded():
            return super().update(**kwargs)
        if "phone" in kwargs and ({"phone_hash", "phone_verified_at"} & kwargs.keys()):
            raise ValueError("phone_hash et phone_verified_at se déduisent de phone.")
        if "phone" in kwargs and kwargs["phone"] is not None:
            normalized = normalize_phone(kwargs["phone"])
            new_hash = blind_index(normalized)
            kwargs["phone"] = normalized
            kwargs["phone_hash"] = new_hash
            # Un numéro réellement modifié n'est plus vérifié ; le même numéro garde sa preuve.
            kwargs["phone_verified_at"] = Case(
                When(phone_hash=new_hash, then=F("phone_verified_at")),
                default=None,
                output_field=models.DateTimeField(null=True),
            )
        elif "phone" in kwargs:
            raise ValueError("Un numéro vide ne s'écrit que par l'anonymisation du compte.")
        return super().update(**kwargs)

    def bulk_update(self, objs: Any, fields: Any, *args: Any, **kwargs: Any) -> int:
        if self._guarded() and {"phone", "phone_hash"} & set(fields):
            raise ValueError(
                "bulk_update ne peut pas modifier phone : utiliser save() ou update(phone=...)."
            )
        return super().bulk_update(objs, fields, *args, **kwargs)


class UserManager(BaseUserManager["User"]):
    use_in_migrations = True

    def get_queryset(self) -> UserQuerySet:
        return UserQuerySet(self.model, using=self._db)

    def get_by_natural_key(self, phone: str | None) -> User:
        """Recherche par empreinte ; un numéro invalide équivaut à un compte inconnu."""
        try:
            normalized = normalize_phone(phone)
        except PhoneNumberError:
            raise self.model.DoesNotExist("Aucun compte pour ce numéro.") from None
        return self.get(phone_hash=blind_index(normalized))

    def _create(self, phone: str | None, password: str | None, **extra: Any) -> User:
        normalized = normalize_phone(phone)
        if self.filter(phone_hash=blind_index(normalized)).exists():
            raise phone_taken_error()
        user = self.model(phone=normalized, **extra)
        user.set_password(password)  # mot de passe None => inutilisable
        user.full_clean(
            exclude=["password", "phone_hash"], validate_unique=False, validate_constraints=False
        )
        user.save(using=self._db)
        return user

    def create_user(self, phone: str | None, password: str | None = None, **extra: Any) -> User:
        extra.setdefault("is_staff", extra.get("role") in User.STAFF_ROLES)
        extra.setdefault("is_superuser", False)
        return self._create(phone, password, **extra)

    def create_superuser(
        self, phone: str | None, password: str | None = None, **extra: Any
    ) -> User:
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("role", User.Role.ADMIN)
        if extra["is_staff"] is not True:
            raise ValueError("Un superutilisateur doit avoir is_staff=True.")
        if extra["is_superuser"] is not True:
            raise ValueError("Un superutilisateur doit avoir is_superuser=True.")
        if extra["role"] != User.Role.ADMIN:
            raise ValueError("Un superutilisateur doit avoir le role admin.")
        return self._create(phone, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        CLIENT = "client", "Client"
        PRO = "pro", "Professionnel"
        AMBASSADOR = "ambassador", "Ambassadeur"
        MODERATOR = "moderator", "Modérateur"
        ADMIN = "admin", "Administrateur"

    class Language(models.TextChoices):
        # Langues locales (soussou, pular, malinké) : point ouvert, à ajouter avec leurs contenus.
        FR = "fr", "Français"

    STAFF_ROLES = (Role.MODERATOR, Role.ADMIN)
    enforces_phone_integrity = True

    # `phone` est NULL uniquement pour un compte anonymisé (`services.anonymize_account`).
    phone = EncryptedPhoneField("téléphone", null=True)
    phone_hash = models.CharField(max_length=64, unique=True, editable=False)
    phone_verified_at = models.DateTimeField(null=True, blank=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CLIENT)
    # Second canal du code de connexion (BE-014-a). Seule une adresse VÉRIFIÉE est enregistrée ;
    # les trois colonnes sont remplies ensemble ou vides ensemble. Écrites par `email_services`.
    email = EncryptedEmailField("adresse e-mail", null=True, blank=True, editable=False)
    email_hash = models.CharField(max_length=64, null=True, blank=True, editable=False)
    email_verified_at = models.DateTimeField(null=True, blank=True, editable=False)
    language = models.CharField(max_length=5, choices=Language.choices, default=Language.FR)
    full_name = models.CharField("nom", max_length=100, blank=True)
    # Consentement marketing : distinct de l'acceptation des conditions, FAUX par défaut,
    # horodaté à chaque changement (preuve du consentement ou de son retrait).
    marketing_consent = models.BooleanField(default=False)
    marketing_consent_at = models.DateTimeField(null=True, blank=True)
    # Renseigné à la suppression du compte : données personnelles effacées, ligne conservée.
    anonymized_at = models.DateTimeField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)
    # Avancé pour fermer à jamais les sessions de l'admin Django (BE-067). `db_default` : la
    # version précédente du code insère des comptes sans connaître la colonne.
    session_version = models.PositiveIntegerField(default=0, db_default=0, editable=False)

    objects = UserManager()

    # Le champ n'est pas `unique` (chiffré, non déterministe) : l'unicité est portée par
    # `phone_hash` ; auth.E003/W004 sont donc neutralisés dans les réglages.
    USERNAME_FIELD = "phone"
    REQUIRED_FIELDS: ClassVar[list[str]] = []

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["email_hash"],
                condition=models.Q(email_hash__isnull=False),
                name="uniq_user_email_hash",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    email__isnull=True, email_hash__isnull=True, email_verified_at__isnull=True
                )
                | models.Q(
                    email__isnull=False, email_hash__isnull=False, email_verified_at__isnull=False
                ),
                name="user_email_complete",
            ),
        ]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._persisted_phone_hash = self.__dict__.get("phone_hash") or ""

    def __str__(self) -> str:
        return mask_phone(self.phone)

    @property
    def is_phone_verified(self) -> bool:
        return self.phone_verified_at is not None

    def close_admin_sessions(self) -> None:
        """Toute session de l'admin Django déjà ouverte cesse de valoir (sans enregistrer :
        ajouter `session_version` aux champs écrits)."""
        self.session_version += 1

    def _get_session_auth_hash(self, secret: str | None = None) -> str:
        # Point d'extension commun à l'empreinte de session et à ses clés de repli. Version 0 :
        # empreinte de Django inchangée, personne n'est déconnecté au déploiement.
        if not self.session_version:
            return str(super()._get_session_auth_hash(secret=secret))  # type: ignore[misc]
        return salted_hmac(
            "apps.accounts.User.session",
            f"{self.password}:{self.session_version}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()

    def mark_phone_verified(self) -> None:
        self.phone_verified_at = timezone.now()
        self.save(update_fields=["phone_verified_at"])

    def clean(self) -> None:
        super().clean()
        errors: dict[str, ValidationError] = {}
        try:
            phone_hash = blind_index(normalize_phone(self.phone))
        except PhoneNumberError:
            pass  # déjà signalé par clean_fields
        else:
            if type(self).objects.filter(phone_hash=phone_hash).exclude(pk=self.pk).exists():
                errors["phone"] = phone_taken_error()
        if self.role in self.STAFF_ROLES and not self.is_staff:
            errors["role"] = ValidationError(
                "Ce rôle donne accès au back-office : is_staff doit être activé.", code="staff_role"
            )
        elif self.is_superuser and self.role != self.Role.ADMIN:
            errors["role"] = ValidationError(
                "Un superutilisateur doit avoir le rôle administrateur.", code="superuser_role"
            )
        if errors:
            raise ValidationError(errors)

    def save(self, *args: Any, **kwargs: Any) -> None:
        update_fields = kwargs.get("update_fields")
        if update_fields is None or "phone" in update_fields:
            self._sync_phone()
            if update_fields is not None:
                kwargs["update_fields"] = {*update_fields, "phone_hash", "phone_verified_at"}
        super().save(*args, **kwargs)
        self._persisted_phone_hash = self.phone_hash

    def refresh_from_db(self, *args: Any, **kwargs: Any) -> None:
        super().refresh_from_db(*args, **kwargs)
        self._persisted_phone_hash = self.__dict__.get("phone_hash") or ""

    @property
    def is_anonymized(self) -> bool:
        return self.anonymized_at is not None

    def _sync_phone(self) -> None:
        """Normalise le numéro, recalcule l'empreinte ; un numéro modifié n'est plus vérifié.

        Compte anonymisé : pas de numéro ; l'empreinte devient un HMAC de l'identifiant interne
        (unique, non réversible vers un numéro) et libère le numéro d'origine.
        """
        if self.phone is None and self.is_anonymized and self.pk is not None:
            self.phone_hash = blind_index(f"anonymized:{self.pk}")
            self.phone_verified_at = None
            return
        self.phone = normalize_phone(self.phone)
        self.phone_hash = blind_index(self.phone)
        if self._stored_phone_hash() not in ("", self.phone_hash):
            self.phone_verified_at = None

    def _stored_phone_hash(self) -> str:
        """Empreinte actuellement en base ; relue si l'instance a été chargée partiellement."""
        if self._persisted_phone_hash or self.pk is None:
            return self._persisted_phone_hash
        return (
            type(self)._base_manager.filter(pk=self.pk).values_list("phone_hash", flat=True).first()
            or ""
        )


class Device(models.Model):
    """Appareil d'un utilisateur auquel est lié son jeton de rafraîchissement.

    `refresh_jti` est le `jti` du SEUL jeton de rafraîchissement valide de l'appareil : une
    reconnexion le remplace (l'ancien jeton cesse d'être reconnu), `revoke()` l'efface.

    Délai de grâce (BE-013-b) : la dernière rotation garde le `jti` remplacé, le `jti` émis à sa
    place et son instant. Aucun jeton n'est stocké. Toute écriture de `refresh_jti` passe par
    `start_session`, `rotate_refresh` ou `revoke`.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="devices"
    )
    device_id = models.UUIDField()
    name = models.CharField(max_length=100, blank=True)
    refresh_jti = models.CharField(max_length=64, blank=True)
    # `db_default` / `null` : le code de la version précédente, encore en service pendant un
    # déploiement progressif, insère des appareils sans connaître ces colonnes.
    previous_refresh_jti = models.CharField(max_length=64, blank=True, default="", db_default="")
    rotated_refresh_jti = models.CharField(max_length=64, blank=True, default="", db_default="")
    refresh_rotated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    # Dernière activité exacte (connexion, rotation, rejeu) : jamais montrée à l'utilisateur.
    last_seen_at = models.DateTimeField(default=timezone.now)
    # Dernière connexion par code. NULL : appareil antérieur à la colonne ou créé par l'ancien code.
    last_login_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    LOGIN_FIELDS = ("last_login_at", "last_seen_at")
    ROTATION_FIELDS = ("previous_refresh_jti", "rotated_refresh_jti", "refresh_rotated_at")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "device_id"], name="uniq_device_per_user"),
        ]

    def __str__(self) -> str:
        return f"Appareil {self.pk}"  # jamais le numéro de l'utilisateur

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def shown_last_login_at(self) -> datetime:
        """Seule date d'activité montrée à l'utilisateur.

        Un renouvellement de session ne la change jamais : la liste des appareils ne dit pas quand
        un jeton a été remplacé, donc pas quand rejouer l'ancien. Connexion inconnue : la
        création de l'appareil, qui était elle-même une connexion par code.
        """
        return self.last_login_at or self.created_at

    def record_login(self, at: datetime) -> None:
        """Connexion par code (sans enregistrer)."""
        self.last_login_at = self.last_seen_at = at

    def revoke(self) -> None:
        """Révoque l'appareil : son jeton de rafraîchissement n'est plus reconnu. Idempotent."""
        if self.revoked_at is None:
            self.revoked_at = timezone.now()
        self.refresh_jti = ""
        self._forget_rotation()
        self.save(update_fields=["revoked_at", "refresh_jti", *self.ROTATION_FIELDS])

    def start_session(self, jti: str) -> None:
        """Nouvelle connexion : remplace le jeton courant, aucun jeton antérieur n'est repris."""
        self.refresh_jti = jti
        self._forget_rotation()
        self.save(update_fields=["refresh_jti", *self.ROTATION_FIELDS])

    def rotate_refresh(self, jti: str, *, at: datetime) -> None:
        """Rotation : le jeton courant devient le précédent."""
        self.previous_refresh_jti = self.refresh_jti
        self.refresh_jti = self.rotated_refresh_jti = jti
        self.refresh_rotated_at = at
        self.last_seen_at = at
        self.save(update_fields=["refresh_jti", "last_seen_at", *self.ROTATION_FIELDS])

    def accepts_replay(self, jti: str, *, at: datetime, grace: timedelta) -> bool:
        """`jti` est-il le dernier jeton remplacé, présenté dans le délai de grâce ?

        `rotated_refresh_jti` doit encore être le courant : la version précédente du code remplace
        `refresh_jti` sans toucher à l'historique, qui a alors une génération de retard.
        L'écart est pris en valeur absolue : une horloge très en retard ne fait pas accepter le
        jeton sans limite. Cela ne réduit PAS la borne haute : si l'horloge du serveur qui traite
        le rejeu retarde de `d` sur celle de la rotation, la fenêtre réelle atteint `grace + d`.
        Les serveurs doivent donc être synchronisés (NTP).
        """
        if self.refresh_rotated_at is None or not self.previous_refresh_jti:
            return False
        return (
            self.rotated_refresh_jti == self.refresh_jti
            and hmac.compare_digest(jti, self.previous_refresh_jti)
            and abs(at - self.refresh_rotated_at) < grace
        )

    def _forget_rotation(self) -> None:
        self.previous_refresh_jti = ""
        self.rotated_refresh_jti = ""
        self.refresh_rotated_at = None


class AdminOtpIssue(models.Model):
    """Trace d'une génération de code OTP depuis le back-office (BE-014-b).

    Ni le code ni le numéro en clair : empreinte du numéro (comme `SmsLog`), deux derniers
    chiffres, et identifiant du compte existant à ce moment-là (pas de clé étrangère : la trace
    ne doit jamais être modifiée par la vie du compte). En lecture seule dans l'admin.
    """

    class Outcome(models.TextChoices):
        GENERATED = "generated", "Code généré"
        REFUSED_STAFF = "refused_staff", "Refus : compte du personnel"
        REFUSED_DISABLED = "refused_disabled", "Refus : compte désactivé"
        REFUSED_QUOTA = "refused_quota", "Refus : quota atteint"
        REFUSED_BUSY = "refused_busy", "Refus : code tout juste généré par un autre membre"
        UNAVAILABLE = "unavailable", "Échec : service indisponible"

    REASON_MAX_LENGTH = 200

    created_at = models.DateTimeField("date", default=timezone.now, db_index=True)
    # PROTECT : un membre qui a généré des codes se désactive, il ne se supprime pas.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        verbose_name="membre",
    )
    recipient_hash = models.CharField(max_length=64, db_index=True)
    recipient_hint = models.CharField("numéro", max_length=8)
    account_id = models.PositiveBigIntegerField("compte", null=True, blank=True)
    outcome = models.CharField("résultat", max_length=20, choices=Outcome.choices)
    reason = models.CharField("motif", max_length=REASON_MAX_LENGTH)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "code généré par le personnel"
        verbose_name_plural = "codes générés par le personnel"
        default_permissions = ("view",)
        permissions = [("generate_admin_otp", "Peut générer un code de connexion")]

    def __str__(self) -> str:
        return f"Génération {self.pk}"


class AppendOnlyQuerySet(models.QuerySet["LegalAcceptance"]):
    def update(self, **kwargs: Any) -> Never:
        raise TypeError("Un accord enregistré ne se modifie pas.")

    def delete(self) -> Never:
        raise TypeError("Un accord enregistré ne s'efface pas.")


class LegalAcceptance(models.Model):
    """Accord donné par une personne à la version d'un texte (BE-075) : la preuve, écrite une fois.

    Ni adresse IP, ni appareil, ni numéro. Conservée à la suppression du compte : elle ne désigne
    alors plus qu'un compte anonyme.
    """

    class Document(models.TextChoices):
        TERMS = "terms", "Conditions d'utilisation"
        PRIVACY = "privacy", "Politique de confidentialité"
        PUBLIC_PROFILE = "public_profile", "Informations publiques de la vitrine"

    class Context(models.TextChoices):
        SIGNUP = "signup", "Premier accord (inscription)"
        NEW_VERSION = "new_version", "Nouvelle version"
        SHOP_CREATION = "shop_creation", "Création de la vitrine"

    # PROTECT : un compte ne s'efface pas, il s'anonymise. Index : la contrainte d'unicité suffit.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="+",
        db_index=False,
        verbose_name="compte",
    )
    document = models.CharField(max_length=20, choices=Document.choices)
    version = models.CharField(max_length=20)
    context = models.CharField("contexte", max_length=20, choices=Context.choices)
    accepted_at = models.DateTimeField("date (UTC)", default=timezone.now)

    objects = AppendOnlyQuerySet.as_manager()

    class Meta:
        ordering = ["-id"]
        verbose_name = "accord sur un texte"
        verbose_name_plural = "accords sur les textes"
        default_permissions = ("view",)
        constraints = [
            models.UniqueConstraint(
                fields=["user", "document", "version"], name="uniq_legal_acceptance"
            ),
        ]

    def __str__(self) -> str:
        return f"Accord {self.pk}"

    def save(self, *args: Any, **kwargs: Any) -> None:
        if not self._state.adding:
            raise TypeError("Un accord enregistré ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> Never:
        raise TypeError("Un accord enregistré ne s'efface pas.")


class EmailChange(models.Model):
    """Changement d'adresse à signaler au titulaire (BE-014-a). L'ancienne adresse, chiffrée, n'est
    gardée que jusqu'à l'envoi de l'avertissement."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=10)
    previous_email = EncryptedEmailField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        default_permissions = ()

    def __str__(self) -> str:
        return f"Changement d'adresse {self.pk}"
