import uuid

from django.db.models import Q
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import generics, viewsets
from rest_framework.permissions import AllowAny

from apps.fitment.services import get_spec

from .filters import ProductFilter
from .models import Brand, CarModel3D, Category
from .selectors import annotate_listing, product_base
from .serializers import (
    BrandSerializer,
    CarModel3DSerializer,
    CategorySerializer,
    ProductDetailSerializer,
    ProductListSerializer,
)


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                "type",
                OpenApiTypes.STR,
                description="Limit brands to products of this type.",
            )
        ]
    )
)
@extend_schema(tags=["catalog"])
class BrandViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Brand.objects.filter(products__is_active=True, products__showroom_only=False).distinct()
    serializer_class = BrandSerializer
    permission_classes = (AllowAny,)
    pagination_class = None
    lookup_field = "slug"

    def get_queryset(self):
        product_type = self.request.query_params.get("type")
        product_filters = Q(products__is_active=True, products__showroom_only=False)
        if product_type:
            product_filters &= Q(products__type=product_type)
        return Brand.objects.filter(product_filters).distinct()


@extend_schema(tags=["catalog"])
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    permission_classes = (AllowAny,)
    pagination_class = None
    lookup_field = "slug"


@extend_schema(tags=["catalog"])
class CarModel3DListView(generics.ListAPIView):
    serializer_class = CarModel3DSerializer
    permission_classes = (AllowAny,)
    pagination_class = None

    def get_queryset(self):
        return (
            CarModel3D.objects.filter(is_active=True)
            .filter(
                Q(wheel_anchors__wheels__isnull=False)
                | Q(
                    detection_status=CarModel3D.DetectionStatus.OK,
                    detected_anchors__wheels__isnull=False,
                )
            )
            .select_related("vehicle_model__make")
        )


@extend_schema_view(
    list=extend_schema(
        parameters=[
            OpenApiParameter(
                "showroom",
                OpenApiTypes.BOOL,
                description="Include display-only wheels reserved for the 3D showroom.",
            )
        ]
    ),
    retrieve=extend_schema(
        parameters=[
            OpenApiParameter(
                "vehicle",
                OpenApiTypes.UUID,
                description="Vehicle generation id: adds a `fitment` result to every variant",
            ),
            OpenApiParameter(
                "showroom",
                OpenApiTypes.BOOL,
                description="Include display-only wheels reserved for the 3D showroom.",
            ),
        ]
    )
)
@extend_schema(tags=["catalog"])
class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    permission_classes = (AllowAny,)
    lookup_field = "slug"
    filter_backends = (DjangoFilterBackend,)
    filterset_class = ProductFilter

    def get_queryset(self):
        include_showroom_only = self.request.query_params.get("showroom", "").lower() in {"1", "true"}
        queryset = product_base(include_showroom_only=include_showroom_only)
        if self.action == "retrieve":
            return annotate_listing(queryset, user=self.request.user)
        # The list is annotated by ProductFilter, together with the variant filters.
        return queryset

    def filter_queryset(self, queryset):
        if self.action == "retrieve":
            return queryset
        return super().filter_queryset(queryset)

    def get_serializer_class(self):
        return ProductDetailSerializer if self.action == "retrieve" else ProductListSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()
        vehicle = self.request.query_params.get("vehicle") if self.request else None
        if self.action == "retrieve" and vehicle:
            try:
                context["fitment_spec"] = get_spec(uuid.UUID(vehicle))
            except ValueError:
                pass
        return context
