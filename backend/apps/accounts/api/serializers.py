import re
import uuid
from typing import Any

from django.core.validators import RegexValidator
from drf_spectacular.utils import extend_schema_field, extend_schema_serializer
from rest_framework import serializers

from apps.core.api.fields import StrictFieldsMixin

from .. import selectors
from ..email_address import MAX_EMAIL_LENGTH, mask_email
from ..models import Device, LegalAcceptance, User
from ..phone import mask_phone


class StrictCharField(serializers.CharField):
    """Refuse les non-chaînes (DRF convertit sinon 622123456 en « 622123456 »)."""

    def to_internal_value(self, data: object) -> str:
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


# Retours à la ligne et autres caractères de contrôle, séparateurs de ligne Unicode compris.
_CONTROL_CHARACTERS = re.compile("\r\n|[\x00-\x1f\x7f-\x9f\u2028\u2029]")


class SingleLineCharField(StrictCharField):
    """Texte d'une seule ligne : un caractère de contrôle devient une espace, sans refus."""

    def to_internal_value(self, data: object) -> str:
        if isinstance(data, str):
            data = _CONTROL_CHARACTERS.sub(" ", data)
        return super().to_internal_value(data)


class StrictBooleanField(serializers.BooleanField):
    """Booléen JSON strict : refuse `1`, `"yes"`, `null` (un consentement est explicite)."""

    def to_internal_value(self, data: object) -> bool:
        if not isinstance(data, bool):
            self.fail("invalid", input=data)
        return data


class OtpPhoneSerializer(serializers.Serializer):
    phone = StrictCharField(
        max_length=32,
        help_text=(
            "Numéro mobile guinéen, avec ou sans indicatif (`622 12 34 56`, `+224622123456`). "
            "Normalisé au format E.164."
        ),
    )


class OtpRequestSerializer(OtpPhoneSerializer):
    channel = serializers.ChoiceField(
        choices=["sms", "email", "both"],
        required=False,
        help_text=(
            "Où recevoir le code : `sms` (défaut), `email` ou `both`. Sans adresse vérifiée, "
            "le code part par SMS : la réponse ne le dit pas."
        ),
    )


class OtpExpirySerializer(serializers.Serializer):
    expires_in = serializers.IntegerField(help_text="Validité du code, en secondes.")
    challenge_id = serializers.CharField(
        help_text=(
            "Identifiant opaque de cette demande, à renvoyer à `/auth/verify/` avec le code reçu "
            "par SMS. Sans lui ce code est inutilisable. Jamais dans une URL ni un journal."
        )
    )


class StrictUUIDField(serializers.UUIDField):
    """Refuse les non-chaînes (DRF accepte sinon un entier comme UUID)."""

    def to_internal_value(self, data: object) -> uuid.UUID:
        if not isinstance(data, str):
            self.fail("invalid", value=data)
        return super().to_internal_value(data)


class OtpVerifySerializer(serializers.Serializer):
    phone = StrictCharField(
        max_length=32, help_text="Numéro auquel le code a été envoyé (tout format accepté)."
    )
    code = StrictCharField(
        trim_whitespace=False,
        max_length=6,
        validators=[RegexValidator(r"\A[0-9]{6}\Z", "Le code comporte exactement 6 chiffres.")],
        help_text="Code à 6 chiffres reçu par SMS ou donné par l'équipe.",
    )
    challenge_id = StrictCharField(
        required=False,
        trim_whitespace=False,
        max_length=64,
        validators=[RegexValidator(r"\A[A-Za-z0-9_-]+\Z", "Identifiant de demande invalide.")],
        help_text=(
            "`challenge_id` reçu de `/auth/otp/` : obligatoire pour un code reçu par SMS. "
            "Ne pas l'envoyer (ni `null`, ni vide) pour un code donné par l'équipe."
        ),
    )
    device_id = StrictUUIDField(
        help_text=(
            "Identifiant d'installation de l'appareil : UUID v4 généré une fois par l'application "
            "(ex. `crypto.randomUUID()`) et conservé localement."
        )
    )
    device_name = StrictCharField(
        max_length=100,
        required=False,
        allow_blank=True,
        help_text="Nom d'appareil facultatif, affiché à l'utilisateur (ex. « Tecno Spark »).",
    )


class TokenPairSerializer(serializers.Serializer):
    access = serializers.CharField(help_text="JWT d'accès, à envoyer en `Authorization: Bearer`.")
    refresh = serializers.CharField(help_text="Jeton de rafraîchissement, lié à l'appareil.")
    access_expires_in = serializers.IntegerField(help_text="Durée de l'accès, en secondes.")
    refresh_expires_in = serializers.IntegerField(help_text="Durée du rafraîchissement (secondes).")
    is_new_user = serializers.BooleanField(
        help_text="Vrai si le compte vient d'être créé (premier passage) : onboarding."
    )


class RefreshRequestSerializer(serializers.Serializer):
    refresh = StrictCharField(
        max_length=2048,
        help_text="Jeton de rafraîchissement reçu à la connexion ou au dernier tour.",
    )


class RefreshedTokensSerializer(serializers.Serializer):
    access = serializers.CharField(help_text="Nouveau JWT d'accès (`Authorization: Bearer`).")
    refresh = serializers.CharField(
        help_text="Nouveau jeton de rafraîchissement : REMPLACE l'ancien, qui n'est plus valable."
    )
    access_expires_in = serializers.IntegerField(help_text="Durée de l'accès, en secondes.")
    refresh_expires_in = serializers.IntegerField(help_text="Durée du rafraîchissement (secondes).")


@extend_schema_serializer(deprecate_fields=["last_seen_at"])
class DeviceSerializer(serializers.Serializer):
    id = serializers.UUIDField(
        source="device_id", help_text="Identifiant d'installation (celui envoyé à la connexion)."
    )
    name = serializers.CharField(help_text="Nom d'appareil, vide si non fourni.")
    created_at = serializers.DateTimeField()
    last_login_at = serializers.DateTimeField(
        source="shown_last_login_at",
        help_text=(
            "Dernière connexion par code (UTC). Un renouvellement de session ne la change pas. "
            "Connexion antérieure à ce champ : date de création de l'appareil."
        ),
    )
    last_seen_at = serializers.DateTimeField(
        source="shown_last_login_at",
        help_text=(
            "Obsolète : même valeur que `last_login_at`, ce n'est PAS la dernière activité. "
            "Utiliser `last_login_at`."
        ),
    )
    revoked = serializers.SerializerMethodField(help_text="Vrai si l'appareil est déconnecté.")
    is_current = serializers.SerializerMethodField(
        help_text="Vrai pour l'appareil qui fait la requête."
    )

    def get_revoked(self, obj: Device) -> bool:
        return obj.is_revoked

    def get_is_current(self, obj: Device) -> bool:
        return obj.pk == self.context.get("current_device_pk")


# ------------------------------------------------------------------ accords (BE-075)
PENDING_DOCUMENTS = [
    (document.value, document.label)
    for document in (LegalAcceptance.Document.TERMS, LegalAcceptance.Document.PRIVACY)
]


class PendingDocumentSerializer(serializers.Serializer):
    document = serializers.ChoiceField(
        choices=PENDING_DOCUMENTS,
        help_text="`terms` : conditions d'utilisation ; `privacy` : politique de confidentialité.",
    )
    version = serializers.CharField(help_text="Version en ligne, à montrer puis à envoyer.")


class LegalStatusSerializer(serializers.Serializer):
    published = serializers.BooleanField(
        help_text="`false` : aucun texte publié, ne rien demander."
    )
    pending = PendingDocumentSerializer(
        many=True, help_text="Documents à accepter ; vide : rien à demander."
    )


class LegalVersionsSerializer(serializers.Serializer):
    published = serializers.BooleanField(
        help_text="`false` : les conditions et la politique ne sont pas publiées."
    )
    terms_version = serializers.CharField(allow_null=True)
    privacy_version = serializers.CharField(allow_null=True)
    public_profile_version = serializers.CharField(
        allow_null=True,
        help_text=(
            "Version du texte « informations publiques » de la création de vitrine, à renvoyer "
            "dans `public_profile_consent_version`. `null` : ne pas envoyer ce champ."
        ),
    )


class LegalAcceptanceRequestSerializer(StrictFieldsMixin, serializers.Serializer):
    terms_version = StrictCharField(
        max_length=20,
        required=False,
        help_text=(
            "Version des conditions d'utilisation montrée à la personne. Obligatoire si elles "
            "sont dans `legal.pending`, ignorée sinon."
        ),
    )
    privacy_version = StrictCharField(
        max_length=20,
        required=False,
        help_text=(
            "Version de la politique de confidentialité montrée. Obligatoire si elle est dans "
            "`legal.pending`, ignorée sinon."
        ),
    )


# ------------------------------------------------------------------ profil (BE-015)
class ProfileSerializer(serializers.Serializer):
    """Lecture du profil. Le numéro n'est jamais renvoyé en clair (masqué)."""

    id = serializers.IntegerField()
    full_name = serializers.CharField(help_text="Nom affiché ; vide tant que non renseigné.")
    language = serializers.CharField(help_text="Code de langue (`fr`).")
    role = serializers.CharField(help_text="`client`, `pro`, `ambassador`, `moderator`, `admin`.")
    phone_masked = serializers.SerializerMethodField(
        help_text="Numéro masqué, ex. `+224 ******56` (le numéro n'est pas modifiable ici)."
    )
    email_masked = serializers.SerializerMethodField(
        help_text=(
            "Adresse e-mail vérifiée, masquée (`m***@e***.com`) ; `null` s'il n'y en a pas. "
            "Se gère par `/me/email/`."
        )
    )
    marketing_consent = serializers.BooleanField(
        read_only=True,
        help_text="Consentement marketing (lecture seule ici : `PATCH /me/consents/`).",
    )
    marketing_consent_at = serializers.DateTimeField(allow_null=True)
    legal = serializers.SerializerMethodField(
        help_text="Accords restant à donner. Les autres appels ne sont pas bloqués pour autant."
    )

    @extend_schema_field(LegalStatusSerializer)
    def get_legal(self, obj: User) -> dict[str, object]:
        return selectors.legal_status(obj)

    def get_phone_masked(self, obj: User) -> str:
        return mask_phone(obj.phone)

    @extend_schema_field({"type": "string", "nullable": True})
    def get_email_masked(self, obj: User) -> str | None:
        return mask_email(obj.email)


class ProfileUpdateSerializer(serializers.Serializer):
    """PATCH partiel : seuls `full_name` et `language`. Tout autre champ est REFUSÉ (400)."""

    full_name = SingleLineCharField(
        max_length=100,
        allow_blank=True,
        required=False,
        help_text="Nom affiché (100 caractères max, vide pour l'effacer).",
    )
    language = serializers.ChoiceField(
        choices=User.Language.choices, required=False, help_text="Code de langue (`fr`)."
    )

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict):
            unknown = set(data) - set(self.fields)
            if unknown:
                message = "Champ non modifiable ou inconnu."
                raise serializers.ValidationError({name: [message] for name in sorted(unknown)})
        return super().to_internal_value(data)


class ConsentsSerializer(serializers.Serializer):
    marketing = serializers.BooleanField(help_text="Consentement aux communications marketing.")
    marketing_updated_at = serializers.DateTimeField(
        allow_null=True, help_text="Dernier changement (octroi ou retrait), `null` si jamais."
    )


class ConsentsUpdateSerializer(serializers.Serializer):
    marketing = StrictBooleanField(help_text="`true` pour consentir, `false` pour retirer.")

    def to_internal_value(self, data: Any) -> Any:
        if isinstance(data, dict):
            unknown = set(data) - set(self.fields)
            if unknown:
                raise serializers.ValidationError(
                    {name: ["Champ inconnu."] for name in sorted(unknown)}
                )
        return super().to_internal_value(data)


# ------------------------------------------------------------ adresse e-mail (BE-014-a)
class _CodeProofSerializer(StrictFieldsMixin, serializers.Serializer):
    challenge_id = StrictCharField(
        trim_whitespace=False,
        max_length=64,
        validators=[RegexValidator(r"\A[A-Za-z0-9_-]+\Z", "Identifiant de demande invalide.")],
        help_text="`challenge_id` rendu par la demande qui a envoyé ce code.",
    )
    code = StrictCharField(
        trim_whitespace=False,
        max_length=6,
        validators=[RegexValidator(r"\A[0-9]{6}\Z", "Le code comporte exactement 6 chiffres.")],
        help_text="Code à 6 chiffres reçu.",
    )


class EmailConfirmationSerializer(StrictFieldsMixin, serializers.Serializer):
    channel = serializers.ChoiceField(
        choices=["sms", "email"],
        required=False,
        help_text=(
            "Où envoyer le code : au numéro du compte (`sms`, défaut) ou à l'adresse déjà "
            "vérifiée (`email`)."
        ),
    )


class EmailStartSerializer(_CodeProofSerializer):
    email = StrictCharField(
        max_length=MAX_EMAIL_LENGTH + 20,
        help_text="Nouvelle adresse e-mail (ASCII ; un domaine accentué se saisit en `xn--`).",
    )


class EmailProofSerializer(_CodeProofSerializer):
    pass


class EmailMaskedSerializer(serializers.Serializer):
    email_masked = serializers.CharField()


class ChannelsSerializer(serializers.Serializer):
    sms = serializers.BooleanField(help_text="Les codes peuvent partir par SMS.")
    email = serializers.BooleanField(help_text="Les codes peuvent partir par e-mail.")
