"""Sérialiseurs du programme de fidélité. Les bornes métier sont dans `services.py`."""

from typing import Any

from rest_framework import serializers

from ..models import REWARD_MAX_LENGTH, Program, ProgramVersion


class ProgramSerializer(serializers.Serializer):
    """Représentation unique, publique et propriétaire : aucune donnée sur les cartes."""

    kind = serializers.ChoiceField(choices=Program.Kind.choices)
    goal = serializers.IntegerField(help_text="Tampons ou points à réunir.")
    reward = serializers.CharField()
    points_per_visit = serializers.IntegerField(help_text="1 pour des tampons.")


def representation(version: ProgramVersion) -> dict[str, Any]:
    return {
        "kind": version.program.kind,
        "goal": version.goal,
        "reward": version.reward,
        "points_per_visit": version.points_per_visit,
    }


class ProgramCreateSerializer(serializers.Serializer):
    kind = serializers.ChoiceField(choices=Program.Kind.choices)
    goal = serializers.IntegerField(
        help_text="2 à 50 tampons, ou 2 à 100 000 points selon le type."
    )
    reward = serializers.CharField(max_length=REWARD_MAX_LENGTH, allow_blank=True)
    points_per_visit = serializers.IntegerField(
        required=False,
        allow_null=True,
        help_text="Obligatoire pour des points, inférieur à l'objectif ; 1 pour des tampons.",
    )


class ProgramUpdateSerializer(serializers.Serializer):
    goal = serializers.IntegerField(required=False)
    reward = serializers.CharField(max_length=REWARD_MAX_LENGTH, allow_blank=True, required=False)
    points_per_visit = serializers.IntegerField(required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        if "kind" in self.initial_data:
            reason = "Le type ne change pas : arrêtez le programme et créez-en un autre."
            raise serializers.ValidationError({"kind": [reason]})
        return attrs
