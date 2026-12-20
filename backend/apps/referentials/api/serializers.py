from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from ..models import Category, Commune, Quartier, Trade


class CentroidSerializer(serializers.Serializer):
    lat = serializers.FloatField()
    lng = serializers.FloatField()


class _CentroidMixin(serializers.Serializer):
    centroid = serializers.SerializerMethodField()

    @extend_schema_field(CentroidSerializer(allow_null=True))
    def get_centroid(self, obj: Commune | Quartier) -> dict[str, float] | None:
        point = obj.centroid
        if point is None:
            return None
        return {"lat": round(point.y, 6), "lng": round(point.x, 6)}


class QuartierSerializer(_CentroidMixin, serializers.ModelSerializer):
    class Meta:
        model = Quartier
        fields = ["code", "name", "centroid"]


class CommuneSerializer(_CentroidMixin, serializers.ModelSerializer):
    quartiers = QuartierSerializer(many=True, read_only=True)

    class Meta:
        model = Commune
        fields = ["code", "name", "centroid", "quartiers"]


class SubCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["code", "name"]


class CategorySerializer(serializers.ModelSerializer):
    children = SubCategorySerializer(many=True, read_only=True, source="active_children")

    class Meta:
        model = Category
        fields = ["code", "name", "children"]


class TradeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Trade
        fields = ["code", "name"]
