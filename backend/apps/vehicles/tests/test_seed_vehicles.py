import pytest
from django.core.management import call_command

from apps.vehicles.models import VehicleMake

pytestmark = pytest.mark.django_db


def test_seed_reuses_make_with_external_slug():
    make = VehicleMake.objects.create(name="Mercedes-Benz", slug="mercedes")

    call_command("seed_vehicles", verbosity=0)

    make.refresh_from_db()
    assert make.slug == "mercedes"
    assert make.models.filter(name="Clasa C").exists()
