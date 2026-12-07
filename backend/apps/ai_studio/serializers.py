import io

from django.conf import settings
from django.urls import reverse
from drf_spectacular.utils import extend_schema_field
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework import serializers

from apps.catalog.models import ProductVariant
from apps.vehicles.models import UserVehicle

from .models import AIGeneration
from .options import SCENE_CHOICES, STYLE_CHOICES, WHEEL_TYPES

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def normalise_photo(upload) -> bytes:
    """Validate an uploaded photo and re-encode it as a metadata-free JPEG (EXIF/GPS dropped)."""
    if upload.size > settings.AI_STUDIO_MAX_UPLOAD_BYTES:
        limit_mb = settings.AI_STUDIO_MAX_UPLOAD_BYTES / (1024 * 1024)
        raise serializers.ValidationError(f"The photo is too large; the limit is {limit_mb:g} MB.")
    try:
        upload.seek(0)
        image = Image.open(upload)
        if image.format not in ALLOWED_FORMATS:
            raise serializers.ValidationError("Upload a JPEG, PNG or WebP photo.")
        width, height = image.size
        if width * height > settings.AI_STUDIO_MAX_PIXELS:
            raise serializers.ValidationError("The photo has too many pixels; use a smaller image.")
        if min(width, height) < settings.AI_STUDIO_MIN_SIDE_PX:
            raise serializers.ValidationError(
                f"The photo is too small; use at least {settings.AI_STUDIO_MIN_SIDE_PX} px per side."
            )
        image.load()
        image = ImageOps.exif_transpose(image)
        if image.mode != "RGB":
            image = image.convert("RGB")
        image.thumbnail((settings.AI_STUDIO_MAX_SIDE_PX, settings.AI_STUDIO_MAX_SIDE_PX))
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=90, optimize=True)
        return output.getvalue()
    except serializers.ValidationError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise serializers.ValidationError("The file is not a readable image.") from exc


class AIGenerationCreateSerializer(serializers.Serializer):
    image = serializers.FileField(required=False)
    scene = serializers.ChoiceField(choices=SCENE_CHOICES)
    style = serializers.ChoiceField(choices=STYLE_CHOICES, default="photo")
    vehicle = serializers.PrimaryKeyRelatedField(
        queryset=UserVehicle.objects.none(),
        required=False,
        error_messages={"does_not_exist": "Choose a car saved in your garage."},
    )
    car_description = serializers.CharField(required=False, allow_blank=True, max_length=500)
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.filter(
            is_active=True,
            product__is_active=True,
            product__showroom_only=False,
            product__type__in=WHEEL_TYPES,
        ),
        required=False,
        allow_null=True,
        error_messages={"does_not_exist": "Choose an active wheel or wheel set."},
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            self.fields["vehicle"].queryset = UserVehicle.objects.filter(user=request.user).select_related(
                "generation__model__make"
            )

    def validate_image(self, upload) -> bytes:
        return normalise_photo(upload)

    def validate_car_description(self, value: str) -> str:
        return " ".join(value.split())

    def validate(self, attrs):
        has_image = attrs.get("image") is not None
        vehicle = attrs.get("vehicle")
        if has_image == bool(vehicle):
            raise serializers.ValidationError(
                {"image": "Choose either a car photo or a saved garage vehicle."}
            )
        if vehicle and attrs.get("scene") == "keep_background":
            raise serializers.ValidationError(
                {"scene": "Choose a scene when generating from saved car details."}
            )
        if not vehicle and attrs.get("car_description"):
            raise serializers.ValidationError(
                {"car_description": "Car details can only be used with a saved garage vehicle."}
            )
        return attrs


class AIChatMessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=("user", "assistant"))
    content = serializers.CharField(max_length=1000, trim_whitespace=True)


class AIStudioChatRequestSerializer(serializers.Serializer):
    vehicle = serializers.PrimaryKeyRelatedField(queryset=UserVehicle.objects.none())
    variant = serializers.PrimaryKeyRelatedField(
        queryset=ProductVariant.objects.filter(
            is_active=True,
            product__is_active=True,
            product__showroom_only=False,
            product__type__in=WHEEL_TYPES,
        ),
        required=False,
        allow_null=True,
        error_messages={"does_not_exist": "Choose an active wheel or wheel set."},
    )
    messages = AIChatMessageSerializer(many=True, min_length=1, max_length=12)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            self.fields["vehicle"].queryset = UserVehicle.objects.filter(user=request.user).select_related(
                "generation__model__make"
            )

    def validate_messages(self, messages):
        if messages[-1]["role"] != "user":
            raise serializers.ValidationError("The latest chat message must be from the user.")
        if sum(len(message["content"]) for message in messages) > 6000:
            raise serializers.ValidationError("Keep the recent conversation under 6,000 characters.")
        return messages


class AIStudioChatResponseSerializer(serializers.Serializer):
    reply = serializers.CharField()


class AIGenerationSerializer(serializers.ModelSerializer):
    variant_name = serializers.SerializerMethodField()
    input_url = serializers.SerializerMethodField()
    result_url = serializers.SerializerMethodField()

    class Meta:
        model = AIGeneration
        fields = (
            "id",
            "status",
            "source",
            "scene",
            "style",
            "vehicle_description",
            "car_description",
            "variant",
            "variant_name",
            "error",
            "input_url",
            "result_url",
            "created_at",
            "finished_at",
        )
        read_only_fields = fields

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_variant_name(self, generation) -> str | None:
        variant = generation.variant
        if variant is None:
            return None
        return f"{variant.product} {variant.summary()}".strip()

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_input_url(self, generation) -> str | None:
        return reverse("ai-generation-input", args=[generation.pk]) if generation.input_image else None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_result_url(self, generation) -> str | None:
        return reverse("ai-generation-result", args=[generation.pk]) if generation.result_image else None


class ChoiceOptionSerializer(serializers.Serializer):
    value = serializers.CharField()
    label = serializers.CharField()


class AIStudioInfoSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    supports_text_to_image = serializers.BooleanField()
    chat_enabled = serializers.BooleanField()
    daily_limit = serializers.IntegerField()
    remaining_today = serializers.IntegerField()
    max_upload_bytes = serializers.IntegerField()
    retention_days = serializers.IntegerField()
    scenes = ChoiceOptionSerializer(many=True)
    styles = ChoiceOptionSerializer(many=True)
