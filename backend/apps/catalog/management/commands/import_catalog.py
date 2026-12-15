from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.catalog.sync import CatalogSyncError, load_rows_from_source, sync_catalog_rows


class Command(BaseCommand):
    help = (
        "Import or sync catalog products, variants, stock, and WebP images from a CSV/JSON file or HTTPS URL. "
        "Supports `|`-separated diameters/PCDs for multi-fitment expansion."
    )

    def add_arguments(self, parser):
        parser.add_argument("source", help="Path to a .csv / .json file or an http(s):// feed URL")
        parser.add_argument(
            "--media-dir",
            default=None,
            help="Directory for relative local `image_source` filenames (defaults to catalog/demo_media)",
        )
        parser.add_argument(
            "--replace-media",
            action="store_true",
            help="Re-fetch, re-optimize to WebP, and replace existing product photos",
        )
        parser.add_argument(
            "--keep-unlisted-variants",
            action="store_true",
            help="Keep older active variants on an updated product instead of soft-deactivating stale SKUs",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Validate and expand rows without writing to the database or uploading media",
        )

    def handle(self, *args, **options):
        media_dir = Path(options["media_dir"]).resolve() if options["media_dir"] else None
        try:
            rows = load_rows_from_source(options["source"])
            summary = sync_catalog_rows(
                rows,
                media_dir=media_dir,
                replace_media=options["replace_media"],
                prune_unlisted_variants=not options["keep_unlisted_variants"],
                dry_run=options["dry_run"],
            )
        except CatalogSyncError as exc:
            raise CommandError(str(exc)) from exc

        for err in summary.errors:
            self.stderr.write(self.style.WARNING(err))

        prefix = "[DRY RUN] " if options["dry_run"] else ""
        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}Catalog sync complete: "
                f"{summary.products_created} products created, {summary.products_updated} updated; "
                f"{summary.variants_created} variants created, {summary.variants_updated} updated, "
                f"{summary.variants_deactivated} deactivated; "
                f"{summary.media_uploaded} images uploaded; {summary.skipped_rows} rows skipped."
            )
        )
