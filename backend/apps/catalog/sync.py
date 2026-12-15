"""
Catalog feed & CSV/JSON importer with fitment-matrix expansion and WebP media upload.

Designed to mirror the vehicles Wheel-Size sync architecture:
- Reads rows from a local CSV/JSON file or remote HTTPS feed URL (`CATALOG_FEED_URL`).
- Expands compact `|`-separated diameters/PCDs (e.g. `17|18|19` x `5x112|5x120`) into
  normalized `ProductVariant` + `StockItem` rows.
- Fetches each product image once (from `--media-dir` or HTTPS URL), optimizes to WebP
  with Pillow, and saves via `STORAGES["default"]` (Cloudflare R2 / S3 in production,
  `MEDIA_ROOT` in local dev) without storing extra copies on the app server.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import requests
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils.text import slugify
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.catalog.models import (
    Badge,
    Brand,
    Category,
    Finish,
    Product,
    ProductMedia,
    ProductType,
    ProductVariant,
    Season,
    WheelStyle,
)
from apps.fitment.normalize import normalize_pcd
from apps.inventory.models import StockItem

logger = logging.getLogger(__name__)

MAX_FEED_BYTES = 10 * 1024 * 1024  # 10 MB safety cap for remote feeds
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB safety cap
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_DIMENSION = 1200
WEBP_QUALITY = 85
REQUEST_TIMEOUT_SECONDS = 15
HTTP_HEADERS = {"User-Agent": "OnlyWheelsCatalogSync/1.0 (+https://onlywheels.tech)"}

BADGE_ALIASES: dict[str, str] = {
    "pick": Badge.OUR_PICK,
    "popular": Badge.BESTSELLER,
    "classic": "",
}
FINISH_ALIASES: dict[str, str] = {
    "machined": Finish.SILVER,
}
STYLE_ALIASES: dict[str, str] = {
    "twin_spoke": WheelStyle.SPLIT_SPOKE,
}

DEFAULT_WIDTH_BY_DIAMETER: dict[int, Decimal] = {
    15: Decimal("6.5"),
    16: Decimal("7.0"),
    17: Decimal("7.5"),
    18: Decimal("8.0"),
    19: Decimal("8.5"),
    20: Decimal("9.0"),
    21: Decimal("9.5"),
    22: Decimal("10.0"),
}

# (default_center_bore_mm, default_et_mm)
DEFAULT_FITMENT_BY_PCD: dict[str, tuple[Decimal, int]] = {
    "4x100": (Decimal("60.1"), 38),
    "4x108": (Decimal("65.1"), 35),
    "5x100": (Decimal("57.1"), 38),
    "5x108": (Decimal("63.4"), 42),
    "5x112": (Decimal("66.6"), 40),
    "5x114.3": (Decimal("67.1"), 40),
    "5x120": (Decimal("72.6"), 35),
    "5x130": (Decimal("71.6"), 45),
}

DEMO_MEDIA_DIR = Path(__file__).resolve().parent / "demo_media"


class CatalogSyncError(Exception):
    pass


@dataclass
class SyncSummary:
    products_created: int = 0
    products_updated: int = 0
    variants_created: int = 0
    variants_updated: int = 0
    variants_deactivated: int = 0
    media_uploaded: int = 0
    skipped_rows: int = 0
    errors: list[str] = field(default_factory=list)


def _normalize_choice(
    raw_value: Any,
    *,
    field_name: str,
    valid_values: list[str],
    aliases: dict[str, str] | None = None,
) -> str:
    value = str(raw_value or "").strip().lower()
    if aliases and value in aliases:
        value = aliases[value]
    if value and value not in valid_values:
        raise CatalogSyncError(f"Invalid {field_name} {raw_value!r}; expected one of: {', '.join(valid_values)}")
    return value


def _parse_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "da", "y"}


def _parse_decimal(value: Any, field_name: str, default: Decimal | None = None) -> Decimal | None:
    if value is None or str(value).strip() == "":
        return default
    try:
        return Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise CatalogSyncError(f"Invalid decimal for {field_name}: {value!r}") from exc


def _parse_int(value: Any, field_name: str, default: int | None = None) -> int | None:
    if value is None or str(value).strip() == "":
        return default
    try:
        return int(str(value).strip())
    except ValueError as exc:
        raise CatalogSyncError(f"Invalid integer for {field_name}: {value!r}") from exc


def _default_weight_kg(product_type: str, diameter_in: int | None) -> Decimal:
    if product_type == ProductType.ACCESSORY:
        return Decimal("0.50")
    extra = Decimal(max((diameter_in or 15) - 15, 0))
    wheel_weight = Decimal("8.00") + extra
    tire_weight = Decimal("7.00") + extra
    if product_type == ProductType.WHEEL:
        return wheel_weight
    if product_type == ProductType.TIRE:
        return tire_weight
    return wheel_weight + tire_weight


def _split_pipe(value: Any) -> list[str]:
    if value is None:
        return []
    return [part.strip() for part in str(value).split("|") if part.strip()]


def _expand_variant_specs(row: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Expand a CSV/JSON row into one or more variant payloads.
    If `diameter_in` or `pcd` contain `|`-separated lists, expand their cartesian product.
    """
    product_type = (row.get("type") or ProductType.WHEEL).strip().lower()
    base_sku = (row.get("sku") or "").strip()
    if not base_sku:
        raise CatalogSyncError("Row is missing required `sku`")

    base_price = _parse_decimal(row.get("price"), "price")
    if base_price is None or base_price <= 0:
        raise CatalogSyncError(f"Row {base_sku} must have a positive `price`")

    old_price = _parse_decimal(row.get("old_price"), "old_price")
    stock = _parse_int(row.get("stock"), "stock", default=12) or 0
    price_step = _parse_decimal(row.get("price_step_per_inch"), "price_step_per_inch", default=Decimal("150.00"))
    finish = _normalize_choice(row.get("finish"), field_name="finish", valid_values=Finish.values, aliases=FINISH_ALIASES)
    season = _normalize_choice(row.get("season"), field_name="season", valid_values=Season.values)
    label = (row.get("label") or "").strip()
    thread_size = (row.get("thread_size") or "").strip()

    diameters_raw = _split_pipe(row.get("diameter_in"))
    pcds_raw = _split_pipe(row.get("pcd"))
    is_expanded = len(diameters_raw) > 1 or len(pcds_raw) > 1

    if product_type == ProductType.ACCESSORY or (not diameters_raw and not pcds_raw):
        dia = _parse_int(row.get("diameter_in"), "diameter_in")
        weight = _parse_decimal(row.get("shipping_weight_kg"), "shipping_weight_kg") or _default_weight_kg(
            product_type, dia
        )
        return [
            {
                "sku": base_sku,
                "label": label,
                "finish": finish,
                "diameter_in": dia,
                "width_in": _parse_decimal(row.get("width_in"), "width_in"),
                "et_mm": _parse_int(row.get("et_mm"), "et_mm"),
                "pcd": normalize_pcd(row.get("pcd") or ""),
                "center_bore_mm": _parse_decimal(row.get("center_bore_mm"), "center_bore_mm"),
                "tire_width_mm": _parse_int(row.get("tire_width_mm"), "tire_width_mm"),
                "tire_aspect": _parse_int(row.get("tire_aspect"), "tire_aspect"),
                "load_index": _parse_int(row.get("load_index"), "load_index"),
                "speed_rating": (row.get("speed_rating") or "").strip().upper(),
                "season": season,
                "thread_size": thread_size,
                "price": base_price,
                "old_price": old_price,
                "shipping_weight_kg": weight,
                "stock": stock,
            }
        ]

    diameters = [_parse_int(d, "diameter_in") for d in diameters_raw] if diameters_raw else [None]
    pcds = [normalize_pcd(p) for p in pcds_raw] if pcds_raw else [""]
    min_dia = min((d for d in diameters if d is not None), default=None)

    explicit_width = _parse_decimal(row.get("width_in"), "width_in")
    explicit_et = _parse_int(row.get("et_mm"), "et_mm")
    explicit_bore = _parse_decimal(row.get("center_bore_mm"), "center_bore_mm")
    explicit_weight = _parse_decimal(row.get("shipping_weight_kg"), "shipping_weight_kg")

    variants: list[dict[str, Any]] = []
    for dia in diameters:
        for pcd in pcds:
            if is_expanded:
                dia_token = str(dia) if dia is not None else "STD"
                pcd_token = pcd.replace(".", "").replace("x", "") if pcd else "UNI"
                sku = f"{base_sku}-{dia_token}-{pcd_token}".upper()
            else:
                sku = base_sku

            default_bore, default_et = DEFAULT_FITMENT_BY_PCD.get(pcd, (Decimal("66.6"), 40))
            width = explicit_width or (DEFAULT_WIDTH_BY_DIAMETER.get(dia, Decimal("8.0")) if dia else None)
            et_mm = explicit_et if explicit_et is not None else (default_et if pcd else None)
            bore = explicit_bore or (default_bore if pcd else None)

            if is_expanded and dia is not None and min_dia is not None and price_step:
                price = base_price + (Decimal(dia - min_dia) * price_step)
                variant_old_price = (old_price + (Decimal(dia - min_dia) * price_step)) if old_price else None
            else:
                price = base_price
                variant_old_price = old_price

            variants.append(
                {
                    "sku": sku,
                    "label": label,
                    "finish": finish,
                    "diameter_in": dia,
                    "width_in": width,
                    "et_mm": et_mm,
                    "pcd": pcd,
                    "center_bore_mm": bore,
                    "tire_width_mm": _parse_int(row.get("tire_width_mm"), "tire_width_mm"),
                    "tire_aspect": _parse_int(row.get("tire_aspect"), "tire_aspect"),
                    "load_index": _parse_int(row.get("load_index"), "load_index"),
                    "speed_rating": (row.get("speed_rating") or "").strip().upper(),
                    "season": season,
                    "thread_size": thread_size,
                    "price": price,
                    "old_price": variant_old_price,
                    "shipping_weight_kg": explicit_weight or _default_weight_kg(product_type, dia),
                    "stock": stock,
                }
            )
    return variants


def _read_image_bytes(image_source: str, media_dir: Path | None) -> bytes:
    parsed = urlparse(image_source)
    if parsed.scheme in {"http", "https"}:
        response = requests.get(image_source, headers=HTTP_HEADERS, timeout=REQUEST_TIMEOUT_SECONDS, stream=True)
        response.raise_for_status()
        chunks: list[bytes] = []
        total = 0
        for chunk in response.iter_content(chunk_size=65536):
            total += len(chunk)
            if total > MAX_IMAGE_BYTES:
                raise CatalogSyncError(f"Image exceeds {MAX_IMAGE_BYTES} bytes limit: {image_source}")
            chunks.append(chunk)
        return b"".join(chunks)

    search_roots = [root for root in (media_dir, DEMO_MEDIA_DIR) if root is not None]
    candidate = Path(image_source)
    if candidate.is_absolute() and candidate.is_file():
        return candidate.read_bytes()
    for root in search_roots:
        resolved = (root / image_source).resolve()
        if resolved.is_file():
            return resolved.read_bytes()
    raise CatalogSyncError(f"Image file not found: {image_source}")


def _optimize_to_webp(raw_bytes: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.width * img.height > MAX_IMAGE_PIXELS:
                raise CatalogSyncError(f"Image exceeds {MAX_IMAGE_PIXELS} pixels limit.")
            img = ImageOps.exif_transpose(img)
            if img.mode not in {"RGB", "RGBA"}:
                img = img.convert("RGB")
            img.thumbnail((MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION), Image.Resampling.LANCZOS)
            out = io.BytesIO()
            img.save(out, format="WEBP", quality=WEBP_QUALITY, method=6)
            return out.getvalue()
    except CatalogSyncError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as exc:
        raise CatalogSyncError(f"Invalid image payload: {exc}") from exc


def _attach_product_media(
    product: Product,
    image_source: str,
    *,
    media_dir: Path | None,
    credit: str,
    credit_url: str,
    replace_media: bool,
) -> bool:
    existing = product.media.first()
    if existing is not None and not replace_media:
        return False

    raw_bytes = _read_image_bytes(image_source, media_dir)
    webp_bytes = _optimize_to_webp(raw_bytes)
    digest = hashlib.sha256(webp_bytes).hexdigest()[:8]
    filename = f"{product.slug}-{digest}.webp"

    media = existing or ProductMedia(product=product)
    old_name = existing.image.name if existing is not None and existing.image else ""
    old_storage = existing.image.storage if existing is not None and existing.image else None

    media.alt = f"{product.brand.name} {product.name}"
    media.credit = credit[:200]
    media.credit_url = credit_url

    if old_name and old_name.endswith(filename):
        media.save(update_fields=["alt", "credit", "credit_url", "updated_at"])
        return False

    media.image.save(filename, ContentFile(webp_bytes), save=False)
    media.save()

    if old_name and old_storage is not None and old_name != media.image.name:
        try:
            old_storage.delete(old_name)
        except Exception as exc:  # pragma: no cover - storage backend cleanup best effort
            logger.warning("Could not delete replaced product media %s: %s", old_name, exc)

    return True


def load_rows_from_source(source: str | Path) -> list[dict[str, Any]]:
    """Load catalog rows from a local CSV/JSON file path or remote HTTP(S) URL."""
    source_str = str(source)
    parsed = urlparse(source_str)
    if parsed.scheme in {"http", "https"}:
        response = requests.get(source_str, headers=HTTP_HEADERS, timeout=REQUEST_TIMEOUT_SECONDS, stream=True)
        response.raise_for_status()
        chunks: list[bytes] = []
        total = 0
        for chunk in response.iter_content(chunk_size=65536):
            total += len(chunk)
            if total > MAX_FEED_BYTES:
                raise CatalogSyncError(f"Catalog feed exceeds {MAX_FEED_BYTES} bytes limit: {source_str}")
            chunks.append(chunk)
        text = b"".join(chunks).decode("utf-8-sig")
        is_json = parsed.path.lower().endswith(".json") or "application/json" in response.headers.get(
            "Content-Type", ""
        )
    else:
        path = Path(source_str)
        if not path.is_file():
            raise CatalogSyncError(f"Catalog source file not found: {path}")
        text = path.read_text(encoding="utf-8-sig")
        is_json = path.suffix.lower() == ".json"

    if is_json:
        payload = json.loads(text)
        if isinstance(payload, dict) and "results" in payload:
            payload = payload["results"]
        if not isinstance(payload, list):
            raise CatalogSyncError("JSON catalog feed must be a list of objects or {'results': [...]}")
        return payload

    reader = csv.DictReader(io.StringIO(text))
    return [dict(row) for row in reader]


def sync_catalog_rows(
    rows: list[dict[str, Any]],
    *,
    media_dir: Path | None = None,
    replace_media: bool = False,
    prune_unlisted_variants: bool = True,
    dry_run: bool = False,
) -> SyncSummary:
    """
    Upsert brands, categories, products, variants, stock, and media from parsed rows.
    """
    summary = SyncSummary()

    for idx, row in enumerate(rows, start=1):
        brand_name = (row.get("brand") or "").strip()
        product_name = (row.get("name") or "").strip()
        if not brand_name or not product_name:
            summary.skipped_rows += 1
            summary.errors.append(f"Row {idx}: missing `brand` or `name`")
            continue

        product_type = (row.get("type") or ProductType.WHEEL).strip().lower()
        if product_type not in ProductType.values:
            summary.skipped_rows += 1
            summary.errors.append(f"Row {idx}: invalid product type {product_type!r}")
            continue

        try:
            style = _normalize_choice(
                row.get("style"), field_name="style", valid_values=WheelStyle.values, aliases=STYLE_ALIASES
            )
            badge = _normalize_choice(
                row.get("badge"), field_name="badge", valid_values=Badge.values, aliases=BADGE_ALIASES
            )
            variant_payloads = _expand_variant_specs(row)
        except CatalogSyncError as exc:
            summary.skipped_rows += 1
            summary.errors.append(f"Row {idx}: {exc}")
            continue

        if dry_run:
            summary.products_updated += 1
            summary.variants_updated += len(variant_payloads)
            continue

        with transaction.atomic():
            brand, _ = Brand.objects.update_or_create(
                slug=slugify(brand_name),
                defaults={"name": brand_name},
            )
            cat_raw = (row.get("category") or "jante-aliaj").strip()
            cat_slug = slugify(cat_raw)
            category, _ = Category.objects.get_or_create(
                slug=cat_slug,
                defaults={"name": cat_raw.replace("-", " ").title(), "product_type": product_type},
            )

            product_slug = (row.get("slug") or "").strip() or slugify(f"{brand_name} {product_name}")
            product, p_created = Product.objects.update_or_create(
                slug=product_slug,
                defaults={
                    "type": product_type,
                    "brand": brand,
                    "category": category,
                    "name": product_name,
                    "style": style,
                    "badge": badge,
                    "description": (row.get("description") or "").strip(),
                    "description_en": (row.get("description_en") or "").strip(),
                    "is_featured": _parse_bool(row.get("is_featured"), default=False),
                    "is_active": _parse_bool(row.get("is_active"), default=True),
                },
            )
            if p_created:
                summary.products_created += 1
            else:
                summary.products_updated += 1

            synced_skus: list[str] = []
            for v_data in variant_payloads:
                stock = v_data.pop("stock")
                sku = v_data.pop("sku")
                synced_skus.append(sku)
                variant, v_created = ProductVariant.objects.update_or_create(
                    sku=sku,
                    defaults={**v_data, "product": product, "is_active": True},
                )
                stock_item, s_created = StockItem.objects.select_for_update().get_or_create(
                    variant=variant,
                    defaults={"quantity": stock},
                )
                if not s_created:
                    new_quantity = stock_item.reserved + stock
                    if stock_item.quantity != new_quantity:
                        stock_item.quantity = new_quantity
                        stock_item.save(update_fields=["quantity", "updated_at"])
                if v_created:
                    summary.variants_created += 1
                else:
                    summary.variants_updated += 1

            if prune_unlisted_variants and synced_skus:
                summary.variants_deactivated += (
                    product.variants.filter(is_active=True).exclude(sku__in=synced_skus).update(is_active=False)
                )

            image_source = (row.get("image_source") or "").strip()
            if image_source:
                try:
                    uploaded = _attach_product_media(
                        product,
                        image_source,
                        media_dir=media_dir,
                        credit=(row.get("credit") or "").strip(),
                        credit_url=(row.get("credit_url") or "").strip(),
                        replace_media=replace_media,
                    )
                    if uploaded:
                        summary.media_uploaded += 1
                except (CatalogSyncError, requests.RequestException) as exc:
                    summary.errors.append(f"Row {idx} ({product_slug}) media warning: {exc}")

    return summary
