import logging

from celery import shared_task
from django.conf import settings

from .sync import load_rows_from_source, sync_catalog_rows

logger = logging.getLogger(__name__)


@shared_task
def sync_catalog_feed_task(feed_url: str | None = None, replace_media: bool = False) -> dict[str, int]:
    """Sync commercial wheel/tire catalog from a configured CSV/JSON feed URL."""
    source = feed_url or getattr(settings, "CATALOG_FEED_URL", "")
    if not source:
        logger.info("Catalog feed sync skipped: CATALOG_FEED_URL is not configured.")
        return {"skipped": 1}

    rows = load_rows_from_source(source)
    summary = sync_catalog_rows(rows, replace_media=replace_media)
    logger.info(
        "Catalog feed sync finished: products +%s/~%s, variants +%s/~%s, media +%s, errors=%s",
        summary.products_created,
        summary.products_updated,
        summary.variants_created,
        summary.variants_updated,
        summary.media_uploaded,
        len(summary.errors),
    )
    return {
        "products_created": summary.products_created,
        "products_updated": summary.products_updated,
        "variants_created": summary.variants_created,
        "variants_updated": summary.variants_updated,
        "media_uploaded": summary.media_uploaded,
        "errors": len(summary.errors),
    }
