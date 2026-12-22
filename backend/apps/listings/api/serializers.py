from django.conf import settings
from rest_framework import serializers

from ..imaging import ALLOWED_CONTENT_TYPES
from ..models import Media
from ..services import variant_urls


class UploadUrlRequestSerializer(serializers.Serializer):
    content_type = serializers.ChoiceField(
        choices=ALLOWED_CONTENT_TYPES,
        help_text="Type MIME exact : image/jpeg, image/png, image/webp.",
    )
    size = serializers.IntegerField(min_value=1, help_text="Taille en octets (5 Mo maximum).")

    def validate_size(self, value: int) -> int:
        if value > int(settings.MEDIA_MAX_BYTES):
            raise serializers.ValidationError("Le fichier dépasse 5 Mo.", code="max_value")
        return value


class PresignedPostSerializer(serializers.Serializer):
    url = serializers.CharField()
    fields = serializers.DictField(  # type: ignore[assignment]  # nom imposé par S3
        child=serializers.CharField()
    )


class UploadUrlResponseSerializer(serializers.Serializer):
    media_id = serializers.UUIDField()
    upload = PresignedPostSerializer()
    expires_in = serializers.IntegerField(help_text="Validité de l'URL, en secondes.")
    max_bytes = serializers.IntegerField()


class MediaSerializer(serializers.ModelSerializer):
    variants = serializers.SerializerMethodField(
        help_text="URL publiques par largeur (200, 600, 1200) ; vide tant que `status` != ready."
    )

    class Meta:
        model = Media
        fields = ["id", "status", "width", "height", "variants"]
        read_only_fields = fields

    def get_variants(self, media: Media) -> dict[str, str]:
        return variant_urls(media)
