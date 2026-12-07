from decimal import Decimal
from math import isfinite

from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MinValueValidator
from django.db import models
from simple_history.models import HistoricalRecords

from apps.core.models import TimeStampedModel
from apps.fitment.normalize import format_tire_size, normalize_pcd, normalize_thread


class ProductType(models.TextChoices):
    WHEEL = "wheel", "Wheel"
    TIRE = "tire", "Tire"
    SET = "set", "Complete wheel set"
    ACCESSORY = "accessory", "Accessory"


class Finish(models.TextChoices):
    SILVER = "silver", "Silver"
    BLACK = "black", "Black"
    BRONZE = "bronze", "Bronze"
    GUNMETAL = "gunmetal", "Gunmetal"
    CHROME = "chrome", "Chrome"
    WHITE = "white", "White"


class Season(models.TextChoices):
    SUMMER = "summer", "Summer"
    WINTER = "winter", "Winter"
    ALL_SEASON = "all_season", "All season"


class WheelStyle(models.TextChoices):
    FIVE_SPOKE = "five_spoke", "5-spoke"
    SPLIT_SPOKE = "split_spoke", "Split 5-spoke"
    Y_SPOKE = "y_spoke", "Y-spoke"
    MULTI_SPOKE = "multi_spoke", "Multi-spoke"
    MESH = "mesh", "Mesh / cross-spoke"


class Badge(models.TextChoices):
    BESTSELLER = "bestseller", "Bestseller"
    NEW = "new", "New design"
    OUR_PICK = "our_pick", "Our pick"
    OFFER = "offer", "Offer"
    SUMMER = "summer", "Summer"
    WINTER = "winter", "Winter"
    SPORT = "sport", "Sport"
    COMPLETE_SET = "set", "Complete set"
    ACCESSORY = "accessory", "Accessory"


class Brand(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    logo = models.ImageField(upload_to="brands/", blank=True)
    description = models.TextField(blank=True)

    class Meta:
        ordering = ("name",)

    def __str__(self) -> str:
        return self.name


class Category(TimeStampedModel):
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, unique=True)
    product_type = models.CharField(max_length=20, choices=ProductType.choices)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("position", "name")
        verbose_name_plural = "categories"

    def __str__(self) -> str:
        return self.name


class Product(TimeStampedModel):
    type = models.CharField(max_length=20, choices=ProductType.choices)
    brand = models.ForeignKey(Brand, on_delete=models.PROTECT, related_name="products")
    category = models.ForeignKey(
        Category, on_delete=models.SET_NULL, null=True, blank=True, related_name="products"
    )
    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True)
    style = models.CharField(
        max_length=20,
        choices=WheelStyle.choices,
        blank=True,
        help_text="Spoke design; also used for the drawn wheel shown until photos are uploaded",
    )
    description = models.TextField("Description (Romanian)", blank=True)
    description_en = models.TextField("Description (English)", blank=True)
    badge = models.CharField(max_length=20, choices=Badge.choices, blank=True)
    is_active = models.BooleanField(default=True)
    showroom_only = models.BooleanField(
        default=False,
        help_text="Show only in the 3D showroom; hide from the catalogue and purchases.",
    )
    is_featured = models.BooleanField(default=False)
    # Denormalized, updated by the reviews app.
    rating_avg = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    rating_count = models.PositiveIntegerField(default=0)

    history = HistoricalRecords()

    class Meta:
        ordering = ("name",)
        indexes = [models.Index(fields=["type", "is_active"])]

    def __str__(self) -> str:
        return f"{self.brand} {self.name}"


class ProductVariant(TimeStampedModel):
    """A purchasable SKU. Which spec fields are used depends on the product type."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    sku = models.CharField("SKU", max_length=64, unique=True)
    label = models.CharField(max_length=120, blank=True, help_text="Free text, mainly for accessories")
    price = models.DecimalField(max_digits=10, decimal_places=2, help_text="RON, VAT included")
    old_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    shipping_weight_kg = models.DecimalField(
        "Shipping weight (kg)",
        max_digits=6,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Packed weight of one unit; required before courier shipping",
    )

    # Wheels and sets
    finish = models.CharField(max_length=20, choices=Finish.choices, blank=True)
    diameter_in = models.PositiveSmallIntegerField("Diameter (in)", null=True, blank=True)
    width_in = models.DecimalField("Width (J)", max_digits=3, decimal_places=1, null=True, blank=True)
    et_mm = models.SmallIntegerField("ET / offset (mm)", null=True, blank=True)
    pcd = models.CharField("PCD", max_length=20, blank=True)
    center_bore_mm = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)

    # Tires and sets
    tire_width_mm = models.PositiveSmallIntegerField(null=True, blank=True)
    tire_aspect = models.PositiveSmallIntegerField(null=True, blank=True)
    load_index = models.PositiveSmallIntegerField(null=True, blank=True)
    speed_rating = models.CharField(max_length=2, blank=True)
    season = models.CharField(max_length=20, choices=Season.choices, blank=True)
    tire_size = models.CharField(max_length=20, blank=True, editable=False, db_index=True)

    # Accessories (lug nuts/bolts)
    thread_size = models.CharField(max_length=20, blank=True)

    history = HistoricalRecords()

    class Meta:
        ordering = ("price",)
        indexes = [
            models.Index(fields=["pcd"]),
            models.Index(fields=["diameter_in"]),
            models.Index(fields=["product", "is_active", "price"]),
            models.Index(fields=["is_active", "pcd", "center_bore_mm", "diameter_in"]),
        ]
        constraints = [
            models.CheckConstraint(condition=models.Q(price__gte=0), name="variant_price_gte_0"),
            models.CheckConstraint(
                condition=models.Q(shipping_weight_kg__isnull=True) | models.Q(shipping_weight_kg__gt=0),
                name="variant_shipping_weight_gt_0",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product} [{self.sku}]"

    def summary(self) -> str:
        """Short spec line, e.g. 19" · 8.5J · 5x112 · ET35 (same format as the frontend)."""
        product_type = self.product.type
        if product_type == ProductType.ACCESSORY:
            return self.label
        load = f"{self.load_index}{self.speed_rating}" if self.load_index else ""
        tire = " ".join(part for part in (self.tire_size, load) if part)
        if product_type == ProductType.TIRE:
            return tire
        wheel = " · ".join(
            part
            for part in (
                f'{self.diameter_in}"' if self.diameter_in else "",
                f"{format(self.width_in.normalize(), 'f')}J" if self.width_in is not None else "",
                self.pcd.replace("x", "×"),
                f"ET{self.et_mm}" if self.et_mm is not None else "",
            )
            if part
        )
        return f"{wheel} · {self.tire_size}" if product_type == ProductType.SET and self.tire_size else wheel

    def clean(self) -> None:
        if self.pcd:
            try:
                self.pcd = normalize_pcd(self.pcd)
            except ValueError as exc:
                raise ValidationError({"pcd": str(exc)}) from exc
        product_type = self.product.type if self.product_id else None
        if product_type in (ProductType.WHEEL, ProductType.SET):
            missing = [
                f
                for f in ("diameter_in", "width_in", "et_mm", "pcd", "center_bore_mm")
                if getattr(self, f) in (None, "")
            ]
            if missing:
                raise ValidationError({f: "Required for wheels and sets." for f in missing})
        if product_type == ProductType.TIRE:
            missing = [
                f
                for f in ("tire_width_mm", "tire_aspect", "diameter_in")
                if getattr(self, f) is None
            ]
            if missing:
                raise ValidationError({f: "Required for tires." for f in missing})

    def save(self, *args, **kwargs):
        if self.pcd:
            self.pcd = normalize_pcd(self.pcd)
        if self.thread_size:
            self.thread_size = normalize_thread(self.thread_size)
        if self.tire_width_mm and self.tire_aspect and self.diameter_in:
            self.tire_size = format_tire_size(self.tire_width_mm, self.tire_aspect, self.diameter_in)
        else:
            self.tire_size = ""
        super().save(*args, **kwargs)


class ProductMedia(TimeStampedModel):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="media")
    image = models.ImageField(upload_to="products/")
    alt = models.CharField(max_length=150, blank=True)
    position = models.PositiveSmallIntegerField(default=0)
    credit = models.CharField(max_length=200, blank=True, help_text="Author + licence, required for CC photos")
    credit_url = models.URLField(blank=True)

    class Meta:
        ordering = ("position", "created_at")
        verbose_name_plural = "product media"

    def __str__(self) -> str:
        return self.alt or self.image.name


class Model3D(TimeStampedModel):
    """Wheel model for the 3D showroom (phase 2). Finishes only swap materials in the browser."""

    product = models.OneToOneField(Product, on_delete=models.CASCADE, related_name="model_3d")
    glb_file = models.FileField(
        upload_to="models3d/",
        validators=[FileExtensionValidator(["glb"])],
        help_text="glTF binary, Draco-compressed, wheel centred at the origin, 1 unit = 1 m",
    )
    thumbnail = models.ImageField(upload_to="models3d/thumbnails/", blank=True)
    finish_materials = models.JSONField(
        default=dict,
        blank=True,
        help_text='Per finish, e.g. {"silver": {"color": "#c9ccd1", "metalness": 0.9, "roughness": 0.25}}',
    )

    class Meta:
        verbose_name = "3D model"

    def __str__(self) -> str:
        return f"3D model of {self.product}"


class CarModel3D(TimeStampedModel):
    class BodyType(models.TextChoices):
        HATCHBACK = "hatchback", "Hatchback"
        SEDAN = "sedan", "Sedan"
        WAGON = "wagon", "Wagon"
        SUV = "suv", "SUV"
        COUPE = "coupe", "Coupe"

    class Front(models.TextChoices):
        POSITIVE_Z = "+z", "+Z"
        NEGATIVE_Z = "-z", "-Z"
        POSITIVE_X = "+x", "+X"
        NEGATIVE_X = "-x", "-X"

    class DetectionStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        OK = "ok", "Detected"
        FAILED = "failed", "Needs wheel positions"

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=170, unique=True)
    body_type = models.CharField(max_length=20, choices=BodyType.choices)
    glb_file = models.FileField(
        upload_to="models3d/cars/",
        validators=[FileExtensionValidator(["glb"])],
        help_text="glTF binary car model. Keep the nose direction noted in the Front field.",
    )
    length_m = models.DecimalField(
        max_digits=5,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.1"))],
        help_text="Real vehicle length in metres.",
    )
    front = models.CharField(max_length=2, choices=Front.choices, default=Front.POSITIVE_Z)
    vehicle_model = models.ForeignKey(
        "vehicles.VehicleModel",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="showroom_models",
    )
    wheel_anchors = models.JSONField(
        default=dict,
        blank=True,
        help_text='Optional override: {"axis":"x","wheels":[{"x":0,"y":0,"z":0}, ... four points]}',
    )
    detected_anchors = models.JSONField(null=True, blank=True, editable=False)
    detection_status = models.CharField(
        max_length=10,
        choices=DetectionStatus.choices,
        default=DetectionStatus.PENDING,
        editable=False,
    )
    detection_message = models.TextField(blank=True, editable=False)
    attribution = models.CharField(max_length=255)
    source_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=False)
    sort_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ("sort_order", "name")
        verbose_name = "3D car model"
        verbose_name_plural = "3D car models"

    def clean(self) -> None:
        super().clean()
        if not self.attribution.strip():
            raise ValidationError({"attribution": "Credit the model author and licence."})
        if self.wheel_anchors:
            anchors = self.wheel_anchors
            valid = isinstance(anchors, dict) and set(anchors) == {"axis", "wheels"}
            valid = valid and anchors.get("axis") in {"x", "z"}
            wheels = anchors.get("wheels", []) if isinstance(anchors, dict) else []
            valid = valid and isinstance(wheels, list) and len(wheels) == 4
            for wheel in wheels if isinstance(wheels, list) else []:
                valid = valid and isinstance(wheel, dict) and set(wheel) == {"x", "y", "z"}
                if isinstance(wheel, dict):
                    for coordinate in wheel.values():
                        valid = (
                            valid
                            and isinstance(coordinate, (int, float))
                            and not isinstance(coordinate, bool)
                            and isfinite(coordinate)
                        )
            if not valid:
                raise ValidationError(
                    {"wheel_anchors": "Enter an axis (x or z) and exactly four finite x/y/z wheel positions."}
                )

    @property
    def effective_wheel_anchors(self) -> dict | None:
        if self.wheel_anchors:
            return self.wheel_anchors
        if self.detection_status == self.DetectionStatus.OK:
            return self.detected_anchors
        return None

    @property
    def is_usable(self) -> bool:
        return self.effective_wheel_anchors is not None

    def __str__(self) -> str:
        return self.name
