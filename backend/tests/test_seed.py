import pytest
from django.core.management import call_command

from apps.catalog.models import Product, ProductVariant
from apps.fitment import services
from apps.fitment.models import FitmentSpec
from apps.vehicles.models import VehicleGeneration

pytestmark = pytest.mark.django_db


@pytest.fixture
def seeded():
    call_command("seed_demo", verbosity=0)


def test_seed_is_idempotent(seeded):
    counts = (VehicleGeneration.objects.count(), Product.objects.count(), ProductVariant.objects.count())
    call_command("seed_demo", verbosity=0)
    assert counts == (
        VehicleGeneration.objects.count(),
        Product.objects.count(),
        ProductVariant.objects.count(),
    )
    assert counts[0] == FitmentSpec.objects.count() >= 10


def test_seed_includes_new_wheel_models_with_photos_and_sizes(seeded):
    models = {
        ("Enkei", "RPF1"): {14, 15, 16, 17},
        ("Sparco", "Assetto Gara"): {15, 16, 17},
        ("BBS", "RS"): {15},
        ("Dacia", "Duster Extreme Mk2 OEM"): {17},
        ("Audi", "A3 8V Sport OEM"): {17},
        ("BMW", "Style 138"): {17},
    }

    for (brand, name), expected_diameters in models.items():
        product = Product.objects.get(brand__name=brand, name=name, type="wheel")
        diameters = set(
            product.variants.filter(is_active=True).values_list("diameter_in", flat=True)
        )
        photo = product.media.first()

        assert diameters == expected_diameters
        assert photo is not None
        assert photo.image
        assert photo.credit
        assert photo.credit_url or "user-provided" in photo.credit.lower()


def test_every_seeded_car_has_compatible_wheels(seeded, api_client):
    for generation in VehicleGeneration.objects.all():
        response = api_client.get(
            "/api/v1/catalog/products/", {"vehicle": str(generation.pk), "type": "wheel"}
        )
        assert response.json()["count"] > 0, f"No wheels for {generation}"


def test_seed_data_engine_consistency(seeded):
    variants = ProductVariant.objects.select_related("product")
    for spec in FitmentSpec.objects.all():
        expected = {v.pk for v in variants if services.check_variant(spec, v).fits}
        actual = set(
            variants.filter(services.compatible_variants_q(spec)).values_list("pk", flat=True)
        )
        assert actual == expected, spec
