"""apps.accounts.selectors : lectures."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from django.conf import settings
from django.db.models import Count, Q, QuerySet
from django.utils import timezone

from apps.core.periods import Period
from config.settings.prod_checks import legal_version_key

from .models import AdminOtpIssue, Device, LegalAcceptance, User


def devices_of(user: User) -> QuerySet[Device]:
    """Appareils de l'utilisateur, du plus récent au plus ancien (révoqués compris)."""
    return Device.objects.filter(user=user).order_by("-id")


def live_device_pks(user_id: int) -> QuerySet[Device, int]:
    """Appareils encore connectés d'un compte actif (sous-requête).

    Ni révoqués, ni expirés : `last_seen_at` avance à chaque connexion et renouvellement, donc
    au-delà de la durée d'un jeton de rafraîchissement la session ne peut plus être reprise.
    """
    oldest = timezone.now() - settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"]
    return Device.objects.filter(
        user_id=user_id, user__is_active=True, revoked_at__isnull=True, last_seen_at__gt=oldest
    ).values_list("pk", flat=True)


def lock_live_session(user_id: int, device_pk: int) -> bool:
    """Verrouille le compte puis l'appareil ; faux si la session n'est plus valable.

    À appeler dans une transaction : ni suppression du compte ni déconnexion ne passent avant
    sa fin (même ordre de verrous que `anonymize_account` : compte, puis appareil).
    """
    account = User.objects.select_for_update(no_key=True).filter(pk=user_id, is_active=True)
    device = Device.objects.select_for_update().filter(
        pk=device_pk, user_id=user_id, revoked_at__isnull=True
    )
    return bool(account.values_list("pk")) and bool(device.values_list("pk"))


@dataclass(frozen=True)
class NotificationRecipient:
    """Ce qu'il faut savoir d'un compte pour le notifier ; le numéro n'est jamais affiché."""

    phone: str = field(repr=False)
    marketing_consent: bool = False


def notification_recipient(user_id: int) -> NotificationRecipient | None:
    """État actuel du compte ; None s'il est inconnu, désactivé ou supprimé."""
    user = User.objects.filter(pk=user_id, is_active=True, anonymized_at__isnull=True).first()
    if user is None or not user.phone:
        return None
    return NotificationRecipient(phone=user.phone, marketing_consent=user.marketing_consent)


# Comptes de la plateforme ; l'équipe (modérateurs, administrateurs, accès à l'admin) est à part.
SIGNUP_ROLES = (User.Role.CLIENT, User.Role.PRO, User.Role.AMBASSADOR)


def signups(periods: Sequence[Period]) -> list[dict[str, int]]:
    """Pour chaque période, les comptes créés par rôle ACTUEL, supprimés depuis compris. En une
    requête, hors équipe interne."""
    counts = {
        f"{role.value}{index}": Count(
            "pk", filter=Q(role=role, date_joined__gte=p.start, date_joined__lt=p.end)
        )
        for index, p in enumerate(periods)
        for role in SIGNUP_ROLES
    }
    found = User.objects.filter(
        is_staff=False,
        is_superuser=False,
        date_joined__gte=min(p.start for p in periods),
        date_joined__lt=max(p.end for p in periods),
    ).aggregate(**counts)
    return [
        {role.value: found[f"{role.value}{index}"] for role in SIGNUP_ROLES}
        for index in range(len(periods))
    ]


def admin_otp_traces() -> QuerySet[AdminOtpIssue]:
    """Codes générés par l'équipe, pour le journal d'audit (BE-067)."""
    return AdminOtpIssue.objects.all()


def display_names(user_ids: Sequence[int]) -> dict[int, str]:
    """Noms saisis, pour désigner les auteurs du journal ; jamais de numéro."""
    return dict(User.objects.filter(pk__in=user_ids).values_list("pk", "full_name"))


def legal_versions() -> dict[str, object]:
    """Versions en ligne des textes (BE-075) ; None pour un texte non publié."""
    return {
        "published": bool(settings.LEGAL_TERMS_VERSION),
        "terms_version": settings.LEGAL_TERMS_VERSION or None,
        "privacy_version": settings.LEGAL_PRIVACY_VERSION or None,
        "public_profile_version": settings.LEGAL_PUBLIC_PROFILE_VERSION or None,
    }


def pending_documents(user: User) -> list[tuple[str, str]]:
    """(document, version en ligne) à accepter. Un accord vaut tant que sa version n'est pas
    antérieure à la dernière qui en exige un nouveau. Textes publiés seulement."""
    documents = (
        (
            LegalAcceptance.Document.TERMS,
            settings.LEGAL_TERMS_VERSION,
            settings.LEGAL_TERMS_REQUIRED_VERSION,
        ),
        (
            LegalAcceptance.Document.PRIVACY,
            settings.LEGAL_PRIVACY_VERSION,
            settings.LEGAL_PRIVACY_REQUIRED_VERSION,
        ),
    )
    accepted = list(
        LegalAcceptance.objects.filter(
            user=user, document__in=[document for document, _, _ in documents]
        ).values_list("document", "version")
    )
    return [
        (str(document), current)
        for document, current, required in documents
        if not any(
            found == document and legal_version_key(version) >= legal_version_key(required)
            for found, version in accepted
        )
    ]


def legal_status(user: User) -> dict[str, object]:
    """Ce qu'il reste à accepter, dans la version en ligne. Aucune requête si rien n'est publié."""
    if not settings.LEGAL_TERMS_VERSION:
        return {"published": False, "pending": []}
    pending = [
        {"document": document, "version": version} for document, version in pending_documents(user)
    ]
    return {"published": True, "pending": pending}
