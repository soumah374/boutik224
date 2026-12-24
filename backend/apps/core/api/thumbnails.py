"""Forme commune d'une miniature publique dans les réponses."""

from rest_framework import serializers


class ThumbnailSerializer(serializers.Serializer):
    url = serializers.URLField()
    width = serializers.IntegerField()
    height = serializers.IntegerField()
