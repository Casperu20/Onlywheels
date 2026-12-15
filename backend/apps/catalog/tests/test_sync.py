import io
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock

import pytest
from django.core.management import call_command
from PIL import Image

from apps.catalog.models import Badge, Finish, Product, ProductVariant, WheelStyle
from apps.catalog.sync import DEMO_MEDIA_DIR, load_rows_from_source, sync_catalog_rows
from apps.catalog.tasks import sync_catalog_feed_task


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(120, 40, 20)).save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.django_db
def test_sync_expands_pipe_fitments_and_optimizes_local_image_to_webp():
    rows = [
        {
            "sku": "OZ-TEST",
            "brand": "OZ Racing",
            "name": "Leggera HLT",
            "category": "jante-aliaj",
            "type": "wheel",
            "style": "split_spoke",
            "badge": "sport",
            "is_featured": "true",
            "finish": "gunmetal",
            "diameter_in": "17|18",
            "pcd": "5x112|5x120",
            "price": "1200.00",
            "stock": "8",
            "image_source": "oz-ultraleggera.jpg",
        }
    ]

    summary = sync_catalog_rows(rows, media_dir=DEMO_MEDIA_DIR)

    assert summary.products_created == 1
    assert summary.variants_created == 4
    assert summary.media_uploaded == 1
    assert summary.errors == []

    product = Product.objects.get(slug="oz-racing-leggera-hlt")
    assert product.variants.count() == 4
    v17 = ProductVariant.objects.get(sku="OZ-TEST-17-5112")
    v18 = ProductVariant.objects.get(sku="OZ-TEST-18-5120")
    assert v17.price == Decimal("1200.00")
    assert v18.price == Decimal("1350.00")
    assert v18.center_bore_mm == Decimal("72.6")
    assert v18.stock.quantity == 8

    media = product.media.first()
    assert media is not None
    assert media.image.name.endswith(".webp")

    # Second run is idempotent and skips re-uploading existing media
    second = sync_catalog_rows(rows, media_dir=DEMO_MEDIA_DIR)
    assert second.products_updated == 1
    assert second.variants_updated == 4
    assert second.media_uploaded == 0


@pytest.mark.django_db
def test_sync_downloads_remote_image_and_converts_to_webp(monkeypatch):
    fake_resp = Mock()
    fake_resp.iter_content.return_value = [_png_bytes()]
    fake_resp.raise_for_status.return_value = None
    monkeypatch.setattr("apps.catalog.sync.requests.get", lambda *a, **kw: fake_resp)

    rows = [
        {
            "sku": "ENK-RPF1-18-51143",
            "brand": "Enkei",
            "name": "RPF1",
            "category": "jante-aliaj",
            "type": "wheel",
            "finish": "silver",
            "diameter_in": "18",
            "width_in": "8.5",
            "et_mm": "35",
            "pcd": "5x114.3",
            "center_bore_mm": "73.1",
            "price": "1490.00",
            "stock": "4",
            "image_source": "https://cdn.example.com/wheels/rpf1.png",
        }
    ]

    summary = sync_catalog_rows(rows)

    assert summary.products_created == 1
    assert summary.variants_created == 1
    assert summary.media_uploaded == 1
    product = Product.objects.get(slug="enkei-rpf1")
    assert product.media.first().image.name.endswith(".webp")


@pytest.mark.django_db
def test_import_catalog_command_dry_run_and_starter_csv(tmp_path):
    csv_path = tmp_path / "wheels.csv"
    csv_path.write_text(
        "sku,brand,name,category,type,finish,diameter_in,pcd,price,stock\n"
        "AEZ-DRY,AEZ,Panther,jante-aliaj,wheel,black,17|18,5x112,850.00,10\n",
        encoding="utf-8",
    )

    call_command("import_catalog", str(csv_path), "--dry-run")
    assert not Product.objects.filter(slug="aez-panther").exists()

    rows = load_rows_from_source(csv_path)
    assert len(rows) == 1


@pytest.mark.django_db
def test_sync_catalog_feed_task_skips_when_unconfigured(settings):
    settings.CATALOG_FEED_URL = ""
    result = sync_catalog_feed_task()
    assert result == {"skipped": 1}


@pytest.mark.django_db
def test_starter_wheels_csv_syncs_cleanly_with_valid_schema_choices():
    csv_path = Path(__file__).resolve().parents[1] / "data" / "starter_wheels.csv"
    rows = load_rows_from_source(csv_path)
    summary = sync_catalog_rows(rows, media_dir=DEMO_MEDIA_DIR)

    assert summary.skipped_rows == 0
    assert summary.products_created == len(rows)
    for product in Product.objects.all():
        assert product.badge in {"", *Badge.values}
        assert product.style in {"", *WheelStyle.values}
    for variant in ProductVariant.objects.all():
        assert variant.finish in {"", *Finish.values}


@pytest.mark.django_db
def test_sync_rejects_invalid_enum_choices():
    rows = [
        {
            "sku": "BAD-FIN-18",
            "brand": "BBS",
            "name": "Bad Finish",
            "type": "wheel",
            "finish": "neon_pink",
            "diameter_in": "18",
            "pcd": "5x112",
            "price": "1000.00",
            "stock": "4",
        }
    ]

    summary = sync_catalog_rows(rows)

    assert summary.skipped_rows == 1
    assert summary.products_created == 0
    assert any("finish" in err for err in summary.errors)


@pytest.mark.django_db
def test_sync_preserves_stock_reservations_without_integrity_error():
    base_row = {
        "sku": "RES-18-5112",
        "brand": "Borbet",
        "name": "Reserved Wheel",
        "type": "wheel",
        "finish": "silver",
        "diameter_in": "18",
        "pcd": "5x112",
        "price": "800.00",
        "stock": "10",
    }
    sync_catalog_rows([base_row])
    variant = ProductVariant.objects.get(sku="RES-18-5112")
    stock_item = variant.stock
    stock_item.reserved = 4
    stock_item.save(update_fields=["reserved"])

    # Subsequent feed reports 2 free units available while 4 remain reserved.
    summary = sync_catalog_rows([{**base_row, "stock": "2"}])

    assert summary.skipped_rows == 0
    stock_item.refresh_from_db()
    assert stock_item.reserved == 4
    assert stock_item.quantity == 6
    assert stock_item.available == 2


@pytest.mark.django_db
def test_sync_replace_media_deletes_old_file_and_deactivates_stale_variants():
    initial_row = {
        "sku": "REP-WHEEL",
        "brand": "OZ Racing",
        "name": "Superleggera",
        "type": "wheel",
        "finish": "bronze",
        "diameter_in": "17|18|19",
        "pcd": "5x112",
        "price": "1100.00",
        "stock": "4",
        "image_source": "oz-ultraleggera.jpg",
    }
    sync_catalog_rows([initial_row], media_dir=DEMO_MEDIA_DIR)
    product = Product.objects.get(slug="oz-racing-superleggera")
    old_media = product.media.first()
    assert old_media is not None
    old_name = old_media.image.name
    storage = old_media.image.storage
    assert storage.exists(old_name)

    # Re-sync with a different photo and drop the 17" diameter while keeping 18" and 19" active.
    updated_row = {
        **initial_row,
        "diameter_in": "18|19",
        "image_source": "bbs-ch-r.jpg",
    }
    summary = sync_catalog_rows([updated_row], media_dir=DEMO_MEDIA_DIR, replace_media=True)

    assert summary.media_uploaded == 1
    assert summary.variants_deactivated == 1
    new_media = product.media.first()
    assert new_media is not None
    assert new_media.image.name != old_name
    assert storage.exists(new_media.image.name)
    assert not storage.exists(old_name)
    assert ProductVariant.objects.get(sku="REP-WHEEL-17-5112").is_active is False
    assert ProductVariant.objects.get(sku="REP-WHEEL-18-5112").is_active is True
    assert ProductVariant.objects.get(sku="REP-WHEEL-19-5112").is_active is True
