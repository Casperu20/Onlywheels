"""Azure OpenAI image editing through the Azure OpenAI v1 REST API."""

import base64
import binascii
import io
from decimal import Decimal
from urllib.parse import urlsplit

import requests
from django.conf import settings
from PIL import Image

from .base import (
    MAX_RESULT_BYTES,
    AIConfigurationError,
    AIModerationError,
    AIProviderError,
    GenerationRequest,
    GenerationResult,
    ImageProvider,
    error_text,
    looks_like_moderation,
)

_FORMAT_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "WEBP": "image/webp"}
_IMAGE_SIZE = "1024x1024"


class AzureOpenAIProvider(ImageProvider):
    name = "azure_openai"

    @property
    def endpoint(self) -> str:
        return settings.AZURE_OPENAI_ENDPOINT.rstrip("/")

    def check_configuration(self) -> None:
        parsed_endpoint = urlsplit(settings.AZURE_OPENAI_ENDPOINT)
        if (
            not settings.AZURE_OPENAI_API_KEY
            or not settings.AZURE_OPENAI_IMAGE_MODEL
            or parsed_endpoint.scheme != "https"
            or not parsed_endpoint.netloc
            or not parsed_endpoint.path.rstrip("/").endswith("/openai/v1")
            or parsed_endpoint.query
            or parsed_endpoint.fragment
        ):
            raise AIConfigurationError(
                "AZURE_OPENAI_API_KEY, AZURE_OPENAI_IMAGE_MODEL, and an HTTPS "
                "AZURE_OPENAI_ENDPOINT ending in /openai/v1 are required."
            )
        if settings.AZURE_OPENAI_IMAGE_QUALITY not in {"low", "medium", "high"}:
            raise AIConfigurationError("AZURE_OPENAI_IMAGE_QUALITY must be low, medium, or high.")

    def estimate_cost(self) -> Decimal:
        return Decimal(settings.AZURE_OPENAI_COST_PER_IMAGE_USD)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.check_configuration()
        if not request.image_bytes:
            raise AIProviderError("A photo is required.", charged=False)

        try:
            response = requests.post(
                f"{self.endpoint}/images/edits",
                headers={"api-key": settings.AZURE_OPENAI_API_KEY, "Accept": "application/json"},
                data={
                    "model": settings.AZURE_OPENAI_IMAGE_MODEL,
                    "prompt": request.prompt,
                    "size": _IMAGE_SIZE,
                    "quality": settings.AZURE_OPENAI_IMAGE_QUALITY,
                    "output_format": "png",
                },
                files={"image[]": ("input.jpg", request.image_bytes, request.image_content_type)},
                timeout=settings.AI_STUDIO_PROVIDER_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            raise AIProviderError(f"Azure OpenAI request failed: {exc}", charged=None, retryable=True) from exc

        if not response.ok:
            message = f"Azure OpenAI HTTP {response.status_code}: {error_text(response)}"
            if response.status_code in (401, 403):
                raise AIConfigurationError(message)
            if looks_like_moderation(message):
                raise AIModerationError(message, charged=False)
            raise AIProviderError(
                message,
                charged=None if response.status_code >= 500 else False,
                retryable=response.status_code == 429 or response.status_code >= 500,
            )

        try:
            payload = response.json()
            encoded = payload["data"][0]["b64_json"]
            if not isinstance(encoded, str) or len(encoded) > (MAX_RESULT_BYTES * 4 // 3 + 4):
                raise ValueError("invalid or oversized image")
            image_bytes = base64.b64decode(encoded, validate=True)
            if len(image_bytes) > MAX_RESULT_BYTES:
                raise ValueError("oversized image")
            with Image.open(io.BytesIO(image_bytes)) as image:
                image_format = image.format
                image.verify()
        except (ValueError, KeyError, IndexError, TypeError, binascii.Error) as exc:
            raise AIProviderError("Azure OpenAI returned an invalid image response.", charged=True) from exc
        except Exception as exc:
            raise AIProviderError("Azure OpenAI returned an invalid image.", charged=True) from exc

        if image_format not in _FORMAT_TYPES:
            raise AIProviderError(f"Azure OpenAI returned an unsupported image format {image_format}.", charged=True)
        return GenerationResult(
            image_bytes=image_bytes,
            content_type=_FORMAT_TYPES[image_format],
            cost=None,
        )
