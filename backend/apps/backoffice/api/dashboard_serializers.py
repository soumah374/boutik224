"""Réponse du tableau de bord administrateur (BE-066)."""

from typing import Any

from rest_framework import serializers


class SignupsSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    client = serializers.IntegerField()
    pro = serializers.IntegerField()
    ambassador = serializers.IntegerField()


class RevenueSerializer(serializers.Serializer):
    collected = serializers.IntegerField(
        help_text="GNF des paiements confirmés pendant la période, remboursés depuis compris."
    )
    refunded = serializers.IntegerField(help_text="GNF remboursés pendant la période.")
    net = serializers.IntegerField(help_text="`collected` moins `refunded` ; peut être négatif.")


class SmsSpendingSerializer(serializers.Serializer):
    sent = serializers.IntegerField(help_text="SMS acceptés par un fournisseur.")
    cost = serializers.IntegerField(
        allow_null=True,
        help_text=(
            "Estimation en GNF (un SMS long compte pour un). `null` : inconnu, un fournisseur "
            "utilisé n'a pas de prix réglé."
        ),
    )
    providers_without_price = serializers.ListField(child=serializers.CharField())


class AdminFiguresSerializer(serializers.Serializer):
    to = serializers.DateField(source="period.last_day")
    signups = SignupsSerializer(
        help_text="Comptes créés pendant la période, par rôle actuel, hors équipe interne."
    )
    active_pros = serializers.IntegerField(
        help_text=(
            "Vitrines avec une annonce publiée ou un passage confirmé pendant la période, "
            "fermées ou suspendues depuis comprises."
        )
    )
    retention = serializers.FloatField(
        allow_null=True,
        help_text=(
            "Part (0 à 1) des pros actifs de la période précédente encore actifs sur celle-ci ; "
            "`null` si aucun ne l'était. Pour la période affichée, une vitrine fermée ou "
            "suspendue depuis est perdue."
        ),
    )
    reviews = serializers.IntegerField(
        help_text="Avis donnés pendant la période et toujours affichés."
    )
    review_average = serializers.FloatField(
        allow_null=True, help_text="Moyenne de ces avis ; `null` sans avis."
    )
    revenue = RevenueSerializer()
    sms = SmsSpendingSerializer()

    def get_fields(self) -> dict[str, Any]:
        # `from` est un mot réservé de Python.
        return {"from": serializers.DateField(source="period.first_day"), **super().get_fields()}


class AdminDashboardSerializer(serializers.Serializer):
    period = AdminFiguresSerializer()
    previous = AdminFiguresSerializer(help_text="Période de même longueur qui précède.")
    active_shops = serializers.IntegerField(help_text="Vitrines actives aujourd'hui.")
    refunds_due = serializers.IntegerField(
        help_text="GNF restant à rembourser aujourd'hui, quelle que soit la période."
    )
