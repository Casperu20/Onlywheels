import json
from decimal import Decimal
from pathlib import Path

from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils.text import slugify

from apps.catalog.models import Brand, Category, Product, ProductMedia, ProductType, ProductVariant
from apps.inventory.models import StockItem

# DEMO DATA – fictional prices and stock (same spirit as docs/prototype/index.html).
# Photos: openly licensed Wikimedia Commons/Flickr images (CC0 / CC BY / CC BY-SA).
PHOTOS = Path(__file__).resolve().parents[2] / "demo_media"

BRANDS = [
    "BBS", "OZ Racing", "Vossen", "Borbet", "AEZ", "Enkei", "Sparco", "Dacia", "Audi", "BMW",
    "Continental", "Michelin", "OnlyWheels",
]

CATEGORIES = [
    ("jante-aliaj", "Jante aliaj", ProductType.WHEEL),
    ("anvelope-vara", "Anvelope de vară", ProductType.TIRE),
    ("anvelope-iarna", "Anvelope de iarnă", ProductType.TIRE),
    ("roti-complete", "Roți complete", ProductType.SET),
    ("prezoane", "Prezoane și piulițe", ProductType.ACCESSORY),
    ("inele-centrare", "Inele de centrare", ProductType.ACCESSORY),
]


def wheel(sku, finish, dia, width, et, pcd, bore, price, stock, old=None):
    return {
        "sku": sku, "finish": finish, "diameter_in": dia, "width_in": Decimal(width), "et_mm": et,
        "pcd": pcd, "center_bore_mm": Decimal(bore), "price": Decimal(price),
        "old_price": Decimal(old) if old else None, "stock": stock,
    }


def tire(sku, width, aspect, rim, load, speed, season, price, stock):
    return {
        "sku": sku, "tire_width_mm": width, "tire_aspect": aspect, "diameter_in": rim,
        "load_index": load, "speed_rating": speed, "season": season, "price": Decimal(price),
        "stock": stock,
    }


def wheel_set(sku, finish, dia, width, et, pcd, bore, tire_w, tire_a, price, stock):
    variant = wheel(sku, finish, dia, width, et, pcd, bore, price, stock)
    variant.update({"tire_width_mm": tire_w, "tire_aspect": tire_a, "season": "summer"})
    return variant


def accessory(sku, label, price, stock, thread=""):
    return {"sku": sku, "label": label, "thread_size": thread, "price": Decimal(price), "stock": stock}


def default_weight_kg(product_type: str, variant: dict) -> Decimal:
    """Demo packed weight per unit; replace with supplier data before real shipping."""
    if product_type == ProductType.ACCESSORY:
        return Decimal("0.50")
    extra = Decimal(max(variant.get("diameter_in", 15) - 15, 0))
    wheel, tire = Decimal("8.00") + extra, Decimal("7.00") + extra
    if product_type == ProductType.WHEEL:
        return wheel
    if product_type == ProductType.TIRE:
        return tire
    return wheel + tire


PRODUCTS = [
    {
        "type": ProductType.WHEEL, "brand": "BBS", "category": "jante-aliaj", "name": "CH-R",
        "style": "mesh", "badge": "bestseller", "featured": True, "photo": "bbs-ch-r",
        "description": "Jantă turnată cu design multispiță, inspirată din motorsport.",
        "description_en": "Cast wheel with a motorsport-inspired cross-spoke design.",
        "variants": [
            wheel("BBS-CHR-18-80-35-5112", "black", 18, "8.0", 35, "5x112", "82.0", "1690", 12),
            wheel("BBS-CHR-19-85-35-5112", "black", 19, "8.5", 35, "5x112", "82.0", "1890", 16),
            wheel("BBS-CHR-19-85-35-5120", "black", 19, "8.5", 35, "5x120", "82.0", "1890", 8),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "OZ Racing", "category": "jante-aliaj",
        "name": "Ultraleggera", "style": "multi_spoke", "badge": "our_pick", "featured": True,
        "photo": "oz-ultraleggera",
        "description": "Jantă ușoară, cu spițe subțiri, pentru un look sport.",
        "description_en": "Lightweight wheel with slim spokes for a sporty look.",
        "variants": [
            wheel("OZ-ULT-17-75-45-5112", "bronze", 17, "7.5", 45, "5x112", "75.0", "1290", 20),
            wheel("OZ-ULT-18-80-45-5112", "bronze", 18, "8.0", 45, "5x112", "75.0", "1490", 16),
            wheel("OZ-ULT-18-80-35-5112", "bronze", 18, "8.0", 35, "5x112", "75.0", "1490", 12),
            wheel("OZ-ULT-18-80-35-5120", "bronze", 18, "8.0", 35, "5x120", "79.0", "1490", 8),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "Vossen", "category": "jante-aliaj", "name": "HF-5",
        "style": "split_spoke", "badge": "new", "featured": True, "photo": "vossen-hf-5",
        "description": "Design hibrid forjat, pentru mașini premium.",
        "description_en": "Hybrid forged design for premium cars.",
        "variants": [
            wheel("VOS-HF5-19-85-35-5112", "silver", 19, "8.5", 35, "5x112", "66.6", "2250", 8),
            wheel("VOS-HF5-20-90-32-5112", "silver", 20, "9.0", 32, "5x112", "66.6", "2450", 8),
            wheel("VOS-HF5-20-90-32-5112-GM", "gunmetal", 20, "9.0", 32, "5x112", "66.6", "2450", 4),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "Borbet", "category": "jante-aliaj", "name": "Y",
        "style": "y_spoke", "badge": "offer", "featured": True, "photo": "borbet-y",
        "description": "Clasic, robust și accesibil.",
        "description_en": "Classic, sturdy and affordable.",
        "variants": [
            wheel("BOR-Y-17-75-45-5112", "silver", 17, "7.5", 45, "5x112", "57.1", "790", 24, old="920"),
            wheel("BOR-Y-18-80-40-5112", "silver", 18, "8.0", 40, "5x112", "66.6", "890", 24, old="1050"),
            wheel("BOR-Y-18-80-35-5120", "silver", 18, "8.0", 35, "5x120", "72.6", "890", 12, old="1050"),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "AEZ", "category": "jante-aliaj", "name": "Steam",
        "style": "five_spoke", "photo": "aez-steam",
        "description": "Cinci spițe late, finisaj argintiu.",
        "description_en": "Five wide spokes in a silver finish.",
        "variants": [
            wheel("AEZ-STM-18-80-45-5112", "silver", 18, "8.0", 45, "5x112", "66.5", "990", 16),
            wheel("AEZ-STM-19-85-40-5112", "silver", 19, "8.5", 40, "5x112", "66.5", "1150", 12),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "Enkei", "category": "jante-aliaj", "name": "RPF1",
        "style": "split_spoke", "badge": "new", "photo": "enkei-rpf1",
        "description": "Jantă sport cu spițe duble și tehnologie MAT, disponibilă în dimensiuni de 14–17 inch.",
        "description_en": "Twin-spoke sport wheel with MAT technology, available in 14–17 inch sizes.",
        "variants": [
            wheel("ENK-RPF1-14-60-38-4100", "silver", 14, "6.0", 38, "4x100", "67.1", "690", 12),
            wheel("ENK-RPF1-15-70-35-4100", "silver", 15, "7.0", 35, "4x100", "67.1", "790", 16),
            wheel("ENK-RPF1-16-70-35-4100", "silver", 16, "7.0", 35, "4x100", "67.1", "920", 12),
            wheel("ENK-RPF1-16-70-40-51143", "silver", 16, "7.0", 40, "5x114.3", "73.1", "920", 12),
            wheel("ENK-RPF1-17-80-35-51143", "silver", 17, "8.0", 35, "5x114.3", "73.1", "1290", 8),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "Sparco", "category": "jante-aliaj", "name": "Assetto Gara",
        "style": "multi_spoke", "badge": "new", "photo": "sparco-assetto-gara",
        "description": "Jantă ușoară cu design sportiv, disponibilă în dimensiuni de 15–17 inch.",
        "description_en": "Lightweight sport wheel available in 15–17 inch sizes.",
        "variants": [
            wheel("SPA-AG-15-65-35-4100", "black", 15, "6.5", 35, "4x100", "67.1", "720", 12),
            wheel("SPA-AG-16-70-35-4100", "black", 16, "7.0", 35, "4x100", "67.1", "830", 12),
            wheel("SPA-AG-16-70-45-51143", "black", 16, "7.0", 45, "5x114.3", "73.1", "850", 12),
            wheel("SPA-AG-17-75-45-5112", "black", 17, "7.5", 45, "5x112", "57.1", "1050", 8),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "BBS", "category": "jante-aliaj", "name": "RS",
        "style": "mesh", "badge": "new", "photo": "bbs-rs",
        "description": "Jantă clasică BBS cu design mesh și finisaj cromat.",
        "description_en": "Classic BBS mesh wheel with a chrome finish.",
        "variants": [
            wheel("BBS-RS-15-70-25-4100", "chrome", 15, "7.0", 25, "4x100", "57.1", "1190", 8),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "Dacia", "category": "jante-aliaj",
        "name": "Duster Extreme Mk2 OEM", "style": "multi_spoke", "badge": "new",
        "photo": "dacia-duster-extreme",
        "description": "Jantă OEM de 17 inch fotografiată pe Dacia Duster Extreme Mk2.",
        "description_en": "17-inch OEM wheel photographed on the Dacia Duster Extreme Mk2.",
        "variants": [
            wheel("DAC-DUST-17-65-50-51143", "black", 17, "6.5", 50, "5x114.3", "66.1", "1090", 8),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "Audi", "category": "jante-aliaj",
        "name": "A3 8V Sport OEM", "style": "five_spoke", "badge": "new",
        "photo": "audi-a3-8v-sport",
        "replace_photo": True,
        "description": "Jantă OEM de 17 inch fotografiată pe Audi A3 Sportback 8V Sport.",
        "description_en": "17-inch OEM wheel photographed on the Audi A3 Sportback 8V Sport.",
        "variants": [
            wheel("AUD-A3-17-75-51-5112", "silver", 17, "7.5", 51, "5x112", "57.1", "1090", 8),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "BMW", "category": "jante-aliaj",
        "name": "Style 138", "style": "five_spoke", "badge": "new",
        "photo": "bmw-e60-style-138",
        "replace_photo": True,
        "description": "Jantă OEM BMW Style 138 de 17 inch pentru Seria 5 E60/E61.",
        "description_en": "17-inch BMW Style 138 OEM wheel for the 5 Series E60/E61.",
        "variants": [
            wheel("BMW-138-17-75-20-5120", "silver", 17, "7.5", 20, "5x120", "72.6", "1190", 8),
        ],
    },
    {
        "type": ProductType.WHEEL, "brand": "OZ Racing", "category": "jante-aliaj",
        "name": "Superturismo GT", "style": "multi_spoke", "featured": True, "photo": "oz-superturismo-gt",
        "description": "Inspirată din competițiile de turisme.",
        "description_en": "Inspired by touring car racing.",
        "variants": [
            wheel("OZ-STG-17-70-45-5112", "gunmetal", 17, "7.0", 45, "5x112", "75.0", "1090", 8),
            wheel("OZ-STG-18-80-48-5112", "gunmetal", 18, "8.0", 48, "5x112", "75.0", "1190", 12),
        ],
    },
    {
        "type": ProductType.TIRE, "brand": "Continental", "category": "anvelope-vara",
        "name": "PremiumContact 7", "badge": "summer", "featured": True, "photo": "conti-premiumcontact-7",
        "description": "Anvelopă de vară confortabilă, cu frânare scurtă pe ud.",
        "description_en": "Comfortable summer tire with short braking distances in the wet.",
        "variants": [
            tire("CON-PC7-2055516", 205, 55, 16, 91, "V", "summer", "420", 40),
            tire("CON-PC7-2255017", 225, 50, 17, 98, "Y", "summer", "560", 32),
            tire("CON-PC7-2254518", 225, 45, 18, 95, "Y", "summer", "650", 32),
            tire("CON-PC7-2254019", 225, 40, 19, 93, "Y", "summer", "780", 16),
        ],
    },
    {
        "type": ProductType.TIRE, "brand": "Michelin", "category": "anvelope-vara",
        "name": "Pilot Sport 5", "badge": "sport", "featured": True, "photo": "michelin-pilot-sport-5",
        "description": "Aderență sportivă și durată de viață mare.",
        "description_en": "Sporty grip and a long service life.",
        "variants": [
            tire("MIC-PS5-2254517", 225, 45, 17, 94, "Y", "summer", "640", 24),
            tire("MIC-PS5-2254018", 225, 40, 18, 92, "Y", "summer", "720", 24),
            tire("MIC-PS5-2454018", 245, 40, 18, 97, "Y", "summer", "790", 16),
            tire("MIC-PS5-2354019", 235, 40, 19, 96, "Y", "summer", "850", 16),
        ],
    },
    {
        "type": ProductType.TIRE, "brand": "Continental", "category": "anvelope-iarna",
        "name": "WinterContact TS 870 P", "badge": "winter", "photo": "conti-wintercontact",
        "description": "Anvelopă de iarnă pentru zăpadă și drumuri reci.",
        "description_en": "Winter tire for snow and cold roads.",
        "variants": [
            tire("CON-TS870-2055516", 205, 55, 16, 91, "H", "winter", "390", 32),
            tire("CON-TS870-2255017", 225, 50, 17, 98, "V", "winter", "480", 24),
            tire("CON-TS870-2254518", 225, 45, 18, 95, "V", "winter", "560", 16),
        ],
    },
    {
        "type": ProductType.TIRE, "brand": "Michelin", "category": "anvelope-iarna",
        "name": "Pilot Alpin 5", "badge": "winter", "photo": "michelin-pilot-alpin-5",
        "description": "Anvelopă de iarnă performantă pentru mașini puternice.",
        "description_en": "High-performance winter tire for powerful cars.",
        "variants": [
            tire("MIC-PA5-2454518", 245, 45, 18, 100, "V", "winter", "890", 8),
            tire("MIC-PA5-2254019", 225, 40, 19, 93, "V", "winter", "930", 8),
        ],
    },
    {
        "type": ProductType.SET, "brand": "OnlyWheels", "category": "roti-complete",
        "name": "Urban Silver", "style": "y_spoke", "badge": "set", "featured": True, "photo": "set-urban-silver",
        "description": "4 jante 18\" + 4 anvelope de vară, montate și echilibrate.",
        "description_en": "4 × 18\" wheels + 4 summer tires, mounted and balanced.",
        "variants": [
            wheel_set("OW-SET-URB-18", "silver", 18, "8.0", 40, "5x112", "66.6", 225, 45, "7200", 4),
        ],
    },
    {
        "type": ProductType.SET, "brand": "OnlyWheels", "category": "roti-complete",
        "name": "Sport Graphite", "style": "split_spoke", "badge": "set", "photo": "set-sport-graphite",
        "description": "4 jante 19\" + 4 anvelope de vară, montate și echilibrate.",
        "description_en": "4 × 19\" wheels + 4 summer tires, mounted and balanced.",
        "variants": [
            wheel_set("OW-SET-SPG-19", "black", 19, "8.5", 35, "5x112", "66.6", 225, 40, "9800", 3),
        ],
    },
    {
        "type": ProductType.ACCESSORY, "brand": "OnlyWheels", "category": "prezoane",
        "name": "Kit prezoane", "badge": "accessory", "photo": "kit-prezoane",
        "description": "Set de 20 prezoane cu cap conic 60°.",
        "description_en": "Set of 20 wheel bolts with a 60° conical seat.",
        "variants": [
            accessory("OW-BOLT-M14150", "20 × M14×1.5", "190", 50, thread="M14x1.5"),
            accessory("OW-BOLT-M14125", "20 × M14×1.25", "190", 50, thread="M14x1.25"),
        ],
    },
    {
        "type": ProductType.ACCESSORY, "brand": "OnlyWheels", "category": "inele-centrare",
        "name": "Inele de centrare", "badge": "accessory", "photo": "inele-centrare",
        "description": "Set de 4 inele pentru jante cu alezaj mai mare decât butucul.",
        "description_en": "Set of 4 hub-centric rings for wheels with a larger centre bore than the hub.",
        "variants": [
            accessory("OW-RING-820-666", "4 × 82.0 → 66.6 mm", "80", 30),
            accessory("OW-RING-750-571", "4 × 75.0 → 57.1 mm", "80", 30),
            accessory("OW-RING-726-666", "4 × 72.6 → 66.6 mm", "80", 30),
        ],
    },
]


class Command(BaseCommand):
    help = "Create/update demo brands, categories, products, variants and stock. Idempotent."

    @transaction.atomic
    def handle(self, *args, **options):
        brands = {
            name: Brand.objects.update_or_create(slug=slugify(name), defaults={"name": name})[0]
            for name in BRANDS
        }
        categories = {}
        for position, (slug, name, product_type) in enumerate(CATEGORIES):
            categories[slug], _ = Category.objects.update_or_create(
                slug=slug,
                defaults={"name": name, "product_type": product_type, "position": position},
            )

        variant_count = 0
        for data in PRODUCTS:
            product, _ = Product.objects.update_or_create(
                slug=slugify(f"{data['brand']} {data['name']}"),
                defaults={
                    "type": data["type"],
                    "brand": brands[data["brand"]],
                    "category": categories[data["category"]],
                    "name": data["name"],
                    "style": data.get("style", ""),
                    "badge": data.get("badge", ""),
                    "description": data.get("description", ""),
                    "description_en": data.get("description_en", ""),
                    "is_featured": data.get("featured", False),
                    "is_active": True,
                },
            )
            for variant_data in data["variants"]:
                fields = dict(variant_data)
                stock = fields.pop("stock")
                sku = fields.pop("sku")
                fields["shipping_weight_kg"] = default_weight_kg(data["type"], variant_data)
                variant, _ = ProductVariant.objects.update_or_create(
                    sku=sku, defaults={**fields, "product": product, "is_active": True}
                )
                StockItem.objects.update_or_create(variant=variant, defaults={"quantity": stock})
                variant_count += 1
            if data.get("photo"):
                media = product.media.first()
                credit = json.loads((PHOTOS / "credits.json").read_text(encoding="utf-8"))[
                    data["photo"]
                ]
                if media is None or (
                    data.get("replace_photo") and media.credit != photo_credit(credit)
                ):
                    attach_photo(product, data["photo"])

        self.stdout.write(
            self.style.SUCCESS(f"Seeded {len(PRODUCTS)} products with {variant_count} variants.")
        )


def attach_photo(product: Product, name: str) -> None:
    credit = json.loads((PHOTOS / "credits.json").read_text(encoding="utf-8"))[name]
    media = product.media.first()
    if media is None:
        media = ProductMedia(product=product)
    with (PHOTOS / f"{name}.jpg").open("rb") as fh:
        media.image.save(f"{product.slug}.jpg", File(fh), save=False)
    media.alt = f"{product.brand.name} {product.name}"
    media.credit = photo_credit(credit)
    media.credit_url = credit["source"]
    media.save()


def photo_credit(credit: dict[str, str]) -> str:
    provider = credit.get("provider", "Wikimedia Commons")
    author = f"{credit['author']} / {provider}" if provider else credit["author"]
    return f"{author}, {credit['license']}"[:200]
