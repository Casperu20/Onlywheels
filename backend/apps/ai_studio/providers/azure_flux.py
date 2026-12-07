"""FLUX.2-pro image editing through the Microsoft Foundry model endpoint."""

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
_IMAGE_SIZE = 1024


class AzureFluxProvider(ImageProvider):
    name = "azure_flux"
    supports_text_to_image = True

    @property
    def endpoint(self) -> str:
        return settings.AZURE_FLUX_ENDPOINT.rstrip("/")

    def check_configuration(self) -> None:
        parsed_endpoint = urlsplit(settings.AZURE_FLUX_ENDPOINT)
        if (
            not settings.AZURE_OPENAI_API_KEY
            or not settings.AZURE_FLUX_DEPLOYMENT
            or parsed_endpoint.scheme != "https"
            or not parsed_endpoint.netloc
            or not parsed_endpoint.path.rstrip("/").endswith("/providers/blackforestlabs/v1/flux-2-pro")
            or parsed_endpoint.query
            or parsed_endpoint.fragment
        ):
            raise AIConfigurationError(
                "AZURE_OPENAI_API_KEY, AZURE_FLUX_DEPLOYMENT, and an HTTPS "
                "AZURE_FLUX_ENDPOINT ending in /providers/blackforestlabs/v1/flux-2-pro are required."
            )

    def estimate_cost(self) -> Decimal:
        return Decimal(settings.AZURE_FLUX_COST_PER_IMAGE_USD)

    def generate(self, request: GenerationRequest) -> GenerationResult:
        self.check_configuration()
        payload = {
            "model": settings.AZURE_FLUX_DEPLOYMENT,
            "prompt": request.prompt,
            "width": _IMAGE_SIZE,
            "height": _IMAGE_SIZE,
            "n": 1,
            "output_format": "png",
        }
        if request.image_bytes:
            payload["input_image"] = base64.b64encode(request.image_bytes).decode("ascii")
        elif request.reference_image_bytes:
            payload["input_image"] = base64.b64encode(request.reference_image_bytes).decode("ascii")
        if request.image_bytes and request.reference_image_bytes:
            payload["input_image_2"] = base64.b64encode(request.reference_image_bytes).decode("ascii")
        try:
            response = requests.post(
                self.endpoint,
                params={"api-version": "preview"},
                headers={
                    "Authorization": f"Bearer {settings.AZURE_OPENAI_API_KEY}",
                    "Accept": "application/json",
                },
                json=payload,
                timeout=settings.AI_STUDIO_PROVIDER_TIMEOUT_SECONDS,
            )
        except requests.RequestException as exc:
            raise AIProviderError(
                f"Microsoft Foundry FLUX request failed: {exc}",
                charged=None,
                retryable=True,
            ) from exc

        if not response.ok:
            message = f"Microsoft Foundry FLUX HTTP {response.status_code}: {error_text(response)}"
            if response.status_code in (401, 403):
                raise AIConfigurationError(message)
            if looks_like_moderation(message):
                raise AIModerationError(message, charged=None)
            raise AIProviderError(
                message,
                charged=None if response.status_code >= 500 else False,
                retryable=response.status_code == 429 or response.status_code >= 500,
            )

        result = {}
        try:
            result = response.json()
            encoded = result["data"][0]["b64_json"]
            if not isinstance(encoded, str) or len(encoded) > (MAX_RESULT_BYTES * 4 // 3 + 4):
                raise ValueError("invalid or oversized image")
            image_bytes = base64.b64decode(encoded, validate=True)
            if len(image_bytes) > MAX_RESULT_BYTES:
                raise ValueError("oversized image")
        except (ValueError, KeyError, IndexError, TypeError, binascii.Error) as exc:
            if looks_like_moderation(str(result)):
                raise AIModerationError("Microsoft Foundry FLUX rejected the image or prompt.", charged=None) from exc
            raise AIProviderError("Microsoft Foundry FLUX returned an invalid image response.", charged=True) from exc

        try:
            with Image.open(io.BytesIO(image_bytes)) as image:
                image_format = image.format
                image.verify()
        except Exception as exc:
            raise AIProviderError("Microsoft Foundry FLUX returned an invalid image.", charged=True) from exc
        if image_format not in _FORMAT_TYPES:
            raise AIProviderError(
                f"Microsoft Foundry FLUX returned an unsupported image format {image_format}.",
                charged=True,
            )
        return GenerationResult(image_bytes=image_bytes, content_type=_FORMAT_TYPES[image_format], cost=None)
