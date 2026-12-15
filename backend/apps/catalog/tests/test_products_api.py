from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.catalog.models import Model3D, ProductType
from apps.reviews.models import Favorite
from tests.factories import make_generation, make_product, make_tire, make_variant

pytestmark = pytest.mark.django_db

URL = "/api/v1/catalog/products/"
BRANDS_URL = "/api/v1/catalog/brands/"


def slugs(response) -> list[str]:
    assert response.status_code == 200, response.content
    return [p["slug"] for p in response.json()["results"]]


def test_list_is_public_and_shows_cheapest_price(api_client):
    product = make_product(name="CH-R")
    make_variant(product, price="1890", diameter_in=19)
    make_variant(product, price="1690", diameter_in=18, old_price=Decimal("1800"))

    data = api_client.get(URL).json()

    item = data["results"][0]
    assert data["count"] == 1
    assert item["min_price"] == "1690.00"
    assert item["old_price"] == "1800.00"
    assert item["cheapest_variant"]["diameter_in"] == 18
    assert item["diameters"] == [18, 19]
    assert item["is_favorite"] is False


def test_inactive_products_and_variants_are_hidden(api_client):
    make_variant(make_product(is_active=False))
    make_variant(make_product(), is_active=False)

    assert slugs(api_client.get(URL)) == []


def test_showroom_only_product_is_available_only_in_showroom(api_client):
    product = make_product(is_active=False, showroom_only=True)
    make_variant(product, is_active=True)

    assert slugs(api_client.get(URL)) == []
    assert slugs(api_client.get(URL, {"showroom": "1"})) == [product.slug]
    assert api_client.get(f"{URL}{product.slug}/").status_code == 404

    response = api_client.get(f"{URL}{product.slug}/", {"showroom": "1"})
    assert response.status_code == 200
    assert response.json()["showroom_only"] is True


def test_variant_filters_must_match_the_same_variant(api_client):
    product = make_product()
    make_variant(product, diameter_in=18, finish="silver")
    make_variant(product, diameter_in=19, finish="black")

    assert slugs(api_client.get(URL, {"diameter": "18", "finish": "black"})) == []
    assert slugs(api_client.get(URL, {"diameter": "18", "finish": "silver"})) == [product.slug]
    assert slugs(api_client.get(URL, {"diameter": "17,19"})) == [product.slug]


def test_price_reflects_filtered_variant(api_client):
    product = make_product()
    make_variant(product, price="1000", diameter_in=17)
    make_variant(product, price="1500", diameter_in=19)

    item = api_client.get(URL, {"diameter": "19"}).json()["results"][0]

    assert item["min_price"] == "1500.00"
    assert item["cheapest_variant"]["diameter_in"] == 19
    assert item["diameters"] == [19]

    detail = api_client.get(f"{URL}{product.slug}/").json()
    assert detail["diameters"] == [17, 19]


def test_filter_by_type_and_brand(api_client):
    wheel = make_product(brand="BBS")
    tire = make_product(type=ProductType.TIRE, brand="Michelin")
    make_variant(wheel)
    make_tire(tire)

    assert slugs(api_client.get(URL, {"type": "tire"})) == [tire.slug]
    assert slugs(api_client.get(URL, {"brand": "bbs"})) == [wheel.slug]
    assert set(slugs(api_client.get(URL, {"brand": "bbs,michelin"}))) == {wheel.slug, tire.slug}


def test_brand_list_can_be_filtered_by_product_type(api_client):
    make_product(type=ProductType.WHEEL, brand="BBS")
    make_product(type=ProductType.TIRE, brand="Michelin")
    make_product(type=ProductType.ACCESSORY, brand="OnlyWheels")

    response = api_client.get(BRANDS_URL, {"type": ProductType.ACCESSORY})

    assert response.status_code == 200
    assert [brand["slug"] for brand in response.json()] == ["onlywheels"]


def test_price_range_and_in_stock(api_client):
    cheap = make_product()
    expensive = make_product()
    make_variant(cheap, price="500", stock=0)
    make_variant(expensive, price="2500")

    assert slugs(api_client.get(URL, {"price_max": "1000"})) == [cheap.slug]
    assert slugs(api_client.get(URL, {"price_min": "1000"})) == [expensive.slug]
    assert slugs(api_client.get(URL, {"in_stock": "true"})) == [expensive.slug]


def test_vehicle_filter_returns_only_fitting_products(api_client):
    generation = make_generation(pcd="5x112", center_bore="66.6")
    fits = make_product(name="Fits")
    wrong_pcd = make_product(name="Wrong PCD")
    make_variant(fits, pcd="5x112")
    make_variant(wrong_pcd, pcd="5x120")

    assert slugs(api_client.get(URL, {"vehicle": str(generation.pk)})) == [fits.slug]


def test_vehicle_without_fitment_data_returns_nothing(api_client):
    make_variant(make_product())
    generation = make_generation(with_fitment=False)

    assert slugs(api_client.get(URL, {"vehicle": str(generation.pk)})) == []


def test_ordering_by_price(api_client):
    a = make_product(name="A")
    b = make_product(name="B")
    c = make_product(name="C")
    make_variant(c, price="2000")
    make_variant(a, price="2000")
    make_variant(b, price="900")

    assert slugs(api_client.get(URL, {"ordering": "price"})) == [b.slug, a.slug, c.slug]
    assert slugs(api_client.get(URL, {"ordering": "-price"})) == [a.slug, c.slug, b.slug]


def test_search_by_name_brand_and_sku(api_client):
    product = make_product(name="Ultraleggera", brand="OZ Racing")
    variant = make_variant(product)
    make_variant(make_product(name="Other"))

    assert slugs(api_client.get(URL, {"search": "ultra"})) == [product.slug]
    assert slugs(api_client.get(URL, {"search": "oz rac"})) == [product.slug]
    assert slugs(api_client.get(URL, {"search": variant.sku.lower()})) == [product.slug]


def test_is_favorite_for_logged_in_user(auth_client, user):
    product = make_product()
    make_variant(product)
    Favorite.objects.create(user=user, product=product)

    assert auth_client.get(URL).json()["results"][0]["is_favorite"] is True


def test_detail_includes_variants_and_fitment(api_client):
    generation = make_generation(center_bore="66.6")
    product = make_product()
    make_variant(product, center_bore_mm=Decimal("72.6"))
    make_variant(product, pcd="5x120", price="1200")

    plain = api_client.get(f"{URL}{product.slug}/").json()
    assert len(plain["variants"]) == 2
    assert plain["variants"][0]["fitment"] is None
    assert plain["variants"][0]["available"] == 10

    data = api_client.get(f"{URL}{product.slug}/", {"vehicle": str(generation.pk)}).json()
    fitments = [v["fitment"] for v in data["variants"]]
    assert fitments[0] == {"fits": True, "needs_hub_rings": True, "issues": []}
    assert fitments[1]["fits"] is False
    assert "pcd_mismatch" in fitments[1]["issues"]


def test_detail_unknown_slug_is_404(api_client):
    response = api_client.get(f"{URL}does-not-exist/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_detail_description_follows_accept_language(api_client):
    product = make_product(description="Jantă sport", description_en="Sport wheel")
    make_variant(product)

    assert api_client.get(f"{URL}{product.slug}/", HTTP_ACCEPT_LANGUAGE="en").json()["description"] == "Sport wheel"
    assert api_client.get(f"{URL}{product.slug}/", HTTP_ACCEPT_LANGUAGE="ro").json()["description"] == "Jantă sport"


def test_detail_model_3d_is_optional(api_client):
    product = make_product()
    make_variant(product)
    assert api_client.get(f"{URL}{product.slug}/").json()["model_3d"] is None
    assert api_client.get(URL).json()["results"][0]["has_3d"] is False

    Model3D.objects.create(
        product=product,
        glb_file=SimpleUploadedFile("wheel.glb", b"glTF"),
        finish_materials={"silver": {"color": "#c9ccd1"}},
    )
    data = api_client.get(f"{URL}{product.slug}/").json()["model_3d"]
    assert data["glb_file"].endswith(".glb")
    assert data["finish_materials"]["silver"]["color"] == "#c9ccd1"
    assert api_client.get(URL).json()["results"][0]["has_3d"] is True


def test_has_3d_filter_lists_only_products_with_a_model(api_client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    with_model = make_product()
    without_model = make_product()
    make_variant(with_model)
    make_variant(without_model)
    Model3D.objects.create(product=with_model, glb_file=SimpleUploadedFile("wheel.glb", b"glTF"))

    assert slugs(api_client.get(URL, {"has_3d": "true"})) == [with_model.slug]
    assert slugs(api_client.get(URL, {"has_3d": "false"})) == [without_model.slug]


def test_list_has_no_n_plus_one(api_client, django_assert_max_num_queries):
    for _ in range(5):
        product = make_product()
        make_variant(product)
        make_variant(product, diameter_in=19)

    with django_assert_max_num_queries(5):
        assert len(slugs(api_client.get(URL))) == 5
