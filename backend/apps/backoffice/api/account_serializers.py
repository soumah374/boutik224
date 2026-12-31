"""Sérialiseurs des comptes internes et de la suspension (BE-067). Jamais de numéro."""

from typing import Any

from rest_framework import serializers

from apps.accounts import team_services
from apps.accounts.models import User
from apps.core.api.fields import PlainTextField, StrictFieldsMixin, StrictIntegerField
from apps.core.journal import REASON_MAX_LENGTH

from .serializers import MAX_ID


TEAM_ROLES = [(role.value, role.label) for role in User.STAFF_ROLES]


def reason_field() -> PlainTextField:
    return PlainTextField(
        max_length=REASON_MAX_LENGTH,
        help_text="Motif interne, jamais montré à la personne. Pas de numéro ni de nom.",
    )


class ReasonSerializer(StrictFieldsMixin, serializers.Serializer):
    reason = reason_field()


class AccountSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    role = serializers.ChoiceField(choices=User.Role.choices)
    name = serializers.CharField(help_text="Vide si la personne n'a pas saisi de nom.")
    phone_hint = serializers.CharField(help_text="Deux derniers chiffres, ou vide.")
    is_active = serializers.BooleanField(help_text="Faux : compte suspendu ou supprimé.")
    is_anonymized = serializers.BooleanField()
    date_joined = serializers.DateTimeField()
    shop_id = serializers.IntegerField(allow_null=True)


class TeamRoleSerializer(StrictFieldsMixin, serializers.Serializer):
    role = serializers.ChoiceField(choices=TEAM_ROLES)
    reason = reason_field()


class TeamMemberSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    role = serializers.ChoiceField(choices=User.Role.choices)
    name = serializers.CharField(source="full_name")
    phone_hint = serializers.SerializerMethodField(help_text="Deux derniers chiffres.")
    is_active = serializers.BooleanField()

    def get_phone_hint(self, obj: User) -> str:
        return team_services.phone_hint(obj)


class AccountLookupSerializer(StrictFieldsMixin, serializers.Serializer):
    account_id = StrictIntegerField(min_value=1, max_value=MAX_ID, required=False)
    shop_id = StrictIntegerField(min_value=1, max_value=MAX_ID, required=False)
    phone = serializers.CharField(max_length=32, required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if len(attrs) != 1:
            raise serializers.ValidationError(
                "Donnez un seul critère : account_id, shop_id ou phone."
            )
        return attrs
