"""Sérialiseurs de la modération. Ni auteur du signalement, ni numéro, ni nom de compte."""

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.api.fields import PlainTextField, StrictFieldsMixin, StrictIntegerField
from apps.shops import services as shop_services
from apps.trust.models import Dispute, Report

from .. import services
from ..models import ModerationAction
from ..selectors import Content

Target = ModerationAction.Target
CONTENT_TARGETS = [(value, label) for value, label in Target.choices if value != Target.DISPUTE]
MAX_ID = 2**63 - 1


class ContentSerializer(serializers.Serializer):
    status = serializers.CharField(help_text="État du contenu dans son module.")
    shop_id = serializers.IntegerField(help_text="Vitrine concernée.")
    title = serializers.CharField(help_text="Titre de l'annonce, nom de la vitrine, ou vide.")
    text = serializers.CharField()
    reply = serializers.CharField(help_text="Réponse du professionnel à un avis.")
    rating = serializers.IntegerField(allow_null=True, help_text="Note d'un avis.")
    image_url = serializers.SerializerMethodField(help_text="Première photo d'une annonce.")

    @extend_schema_field(serializers.URLField(allow_null=True))
    def get_image_url(self, obj: Content) -> str | None:
        images = sorted(obj.images.values(), key=lambda image: image.width)
        return images[-1].url if images else None


class ReportedContentSerializer(serializers.Serializer):
    target = serializers.ChoiceField(choices=Report.Target.choices)
    target_id = serializers.IntegerField()
    first_reported_at = serializers.DateTimeField()
    report_count = serializers.IntegerField()
    reasons = serializers.ListField(child=serializers.ChoiceField(choices=Report.Reason.choices))
    content = serializers.SerializerMethodField(
        help_text="Nul si le contenu n'existe plus : `keep` clôt alors ses signalements."
    )

    @extend_schema_field(ContentSerializer(allow_null=True))
    def get_content(self, obj: dict[str, Any]) -> Any:
        found = self.context["contents"].get((obj["target"], obj["target_id"]))
        return None if found is None else ContentSerializer(found).data


class ModerationReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = Report
        fields = ["id", "reason", "details", "status", "created_at", "decided_at"]
        read_only_fields = fields


class ModerationActionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ModerationAction
        fields = [
            "id",
            "target",
            "target_id",
            "action",
            "reason",
            "note",
            "moderator_id",
            "created_at",
        ]
        read_only_fields = fields


class ModeratedContentSerializer(serializers.Serializer):
    content = ContentSerializer()
    reports = ModerationReportSerializer(many=True, help_text="Les 50 plus récents.")
    actions = ModerationActionSerializer(many=True, help_text="Les 50 plus récentes.")


def _note() -> PlainTextField:
    return PlainTextField(
        max_length=services.NOTE_MAX_LENGTH,
        help_text="Motif interne, lu par l'équipe seule. Pas de numéro ni de nom de client.",
    )


class ModerationActionWriteSerializer(StrictFieldsMixin, serializers.Serializer):
    target = serializers.ChoiceField(choices=CONTENT_TARGETS)
    target_id = StrictIntegerField(min_value=1, max_value=MAX_ID)
    action = serializers.ChoiceField(choices=ModerationAction.Action.choices)
    reason = serializers.ChoiceField(
        choices=ModerationAction.Reason.choices,
        required=False,
        help_text="Obligatoire pour masquer ou suspendre ; repris dans le message à l'auteur.",
    )
    note = _note()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if attrs["action"] not in services.CONTENT_ACTIONS[attrs["target"]]:
            raise serializers.ValidationError({"action": ["Action impossible sur ce contenu."]})
        if attrs["action"] in services.REMOVALS and not attrs.get("reason"):
            raise serializers.ValidationError({"reason": ["Ce champ est obligatoire."]})
        return attrs


class DisputeDecisionSerializer(StrictFieldsMixin, serializers.Serializer):
    accepted = serializers.BooleanField(help_text="Vrai : le passage est annulé.")
    note = _note()


class QueueFilterSerializer(serializers.Serializer):
    target = serializers.ChoiceField(choices=CONTENT_TARGETS, required=False)


class ActionFilterSerializer(serializers.Serializer):
    target = serializers.ChoiceField(choices=Target.choices, required=False)
    target_id = serializers.IntegerField(min_value=1, max_value=MAX_ID, required=False)


class DisputeShopSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()


class ModerationDisputeSerializer(serializers.ModelSerializer):
    shop = serializers.SerializerMethodField()
    method = serializers.CharField(source="transaction.method")
    confirmed_at = serializers.DateTimeField(source="transaction.confirmed_at", allow_null=True)

    class Meta:
        model = Dispute
        fields = [
            "id",
            "transaction_id",
            "shop",
            "method",
            "confirmed_at",
            "reason",
            "status",
            "created_at",
        ]
        read_only_fields = fields

    @extend_schema_field(DisputeShopSerializer)
    def get_shop(self, obj: Dispute) -> dict[str, Any]:
        shop_id = obj.transaction.shop_id
        return {"id": shop_id, "name": self.context["shops"][shop_id].name}


def dispute_representation(items: list[Dispute]) -> Any:
    shops = shop_services.shop_summaries([item.transaction.shop_id for item in items])
    return ModerationDisputeSerializer(items, many=True, context={"shops": shops}).data
