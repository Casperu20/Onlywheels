from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from . import services
from .models import Address, User
from .pdf_export import personal_data_pdf
from .serializers import (
    AddressSerializer,
    DeleteAccountSerializer,
    GoogleLoginSerializer,
    LoginSerializer,
    NativeAuthResponseSerializer,
    NativeLogoutRequestSerializer,
    NativeRefreshRequestSerializer,
    NativeRefreshResponseSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    RegisterSerializer,
    UserSerializer,
)
from .tokens import clear_auth_cookies, login_response, set_auth_cookies


class Unauthenticated401Mixin:
    """Views without authentication classes would turn AuthenticationFailed into 403; keep it 401."""

    def get_authenticate_header(self, request):
        return 'Bearer realm="api"'


@method_decorator(csrf_protect, name="dispatch")
class PublicAuthView(Unauthenticated401Mixin, APIView):
    """Endpoints used before the user is logged in: no auth, CSRF checked, rate limited."""

    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"


def _logged_in(user, response_status=status.HTTP_200_OK) -> Response:
    update_last_login(None, user)
    response = Response(UserSerializer(user).data, status=response_status)
    return login_response(response, user)


@extend_schema(tags=["auth"])
class RegisterView(PublicAuthView):
    @extend_schema(request=RegisterSerializer, responses={201: UserSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.register_user(**serializer.validated_data)
        return _logged_in(user, status.HTTP_201_CREATED)


@extend_schema(tags=["auth"])
class LoginView(PublicAuthView):
    @extend_schema(request=LoginSerializer, responses={200: UserSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            raise AuthenticationFailed("Invalid email or password.")
        return _logged_in(user)


@extend_schema(tags=["auth"])
class GoogleLoginView(PublicAuthView):
    @extend_schema(request=GoogleLoginSerializer, responses={200: UserSerializer})
    def post(self, request):
        serializer = GoogleLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        info = services.verify_google_credential(serializer.validated_data["credential"])
        user = services.get_or_create_google_user(info)
        return _logged_in(user)


def _validate_active_refresh_token(raw_refresh: str | None) -> dict:
    if not raw_refresh:
        raise AuthenticationFailed("Not logged in.")
    try:
        token_obj = RefreshToken(raw_refresh)
    except TokenError as exc:
        raise InvalidToken(exc.args[0]) from exc
    user_id = token_obj.payload.get(settings.SIMPLE_JWT.get("USER_ID_CLAIM", "user_id"))
    if not user_id or not User.objects.filter(pk=user_id, is_active=True).exists():
        raise AuthenticationFailed("User is inactive or deleted.")
    serializer = TokenRefreshSerializer(data={"refresh": raw_refresh})
    try:
        serializer.is_valid(raise_exception=True)
    except TokenError as exc:
        raise InvalidToken(exc.args[0]) from exc
    return serializer.validated_data


@method_decorator(csrf_protect, name="dispatch")
@extend_schema(tags=["auth"])
class RefreshView(Unauthenticated401Mixin, APIView):
    """Rotates the refresh cookie and issues a new access cookie."""

    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        validated = _validate_active_refresh_token(request.COOKIES.get(settings.AUTH_COOKIE_REFRESH))
        response = Response(status=status.HTTP_204_NO_CONTENT)
        return set_auth_cookies(response, validated["access"], validated.get("refresh"))


@method_decorator(csrf_protect, name="dispatch")
@extend_schema(tags=["auth"])
class LogoutView(APIView):
    permission_classes = (AllowAny,)
    authentication_classes = ()

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        token = request.COOKIES.get(settings.AUTH_COOKIE_REFRESH)
        if token:
            try:
                RefreshToken(token).blacklist()
            except TokenError:
                pass
        return clear_auth_cookies(Response(status=status.HTTP_204_NO_CONTENT))


class NativePublicAuthView(Unauthenticated401Mixin, APIView):
    """Native mobile endpoints: no auth, no cookie CSRF, rate limited."""

    permission_classes = (AllowAny,)
    authentication_classes = ()
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"


def _native_token_pair(user) -> tuple[str, str]:
    refresh = RefreshToken.for_user(user)
    return str(refresh.access_token), str(refresh)


def _native_auth_response(user, response_status=status.HTTP_200_OK) -> Response:
    update_last_login(None, user)
    access, refresh = _native_token_pair(user)
    data = {
        "user": UserSerializer(user).data,
        "access": access,
        "refresh": refresh,
    }
    return Response(data, status=response_status)


@extend_schema(tags=["auth"])
class NativeRegisterView(NativePublicAuthView):
    @extend_schema(request=RegisterSerializer, responses={201: NativeAuthResponseSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.register_user(**serializer.validated_data)
        return _native_auth_response(user, status.HTTP_201_CREATED)


@extend_schema(tags=["auth"])
class NativeLoginView(NativePublicAuthView):
    @extend_schema(request=LoginSerializer, responses={200: NativeAuthResponseSerializer})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            raise AuthenticationFailed("Invalid email or password.")
        return _native_auth_response(user)


@extend_schema(tags=["auth"])
class NativeRefreshView(NativePublicAuthView):
    """Rotates the native refresh token and returns a new access/refresh pair."""

    @extend_schema(request=NativeRefreshRequestSerializer, responses={200: NativeRefreshResponseSerializer})
    def post(self, request):
        req_serializer = NativeRefreshRequestSerializer(data=request.data)
        req_serializer.is_valid(raise_exception=True)
        validated = _validate_active_refresh_token(req_serializer.validated_data["refresh"])
        return Response(validated, status=status.HTTP_200_OK)


@extend_schema(tags=["auth"])
class NativeLogoutView(NativePublicAuthView):
    @extend_schema(request=NativeLogoutRequestSerializer, responses={204: None})
    def post(self, request):
        token = request.data.get("refresh") if isinstance(request.data, dict) else None
        if token:
            try:
                RefreshToken(token).blacklist()
            except TokenError:
                pass
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = (IsAuthenticated,)
    http_method_names = ["get", "patch", "options"]

    def get_object(self):
        return self.request.user


@extend_schema(tags=["auth"])
class PasswordChangeView(APIView):
    permission_classes = (IsAuthenticated,)

    @extend_schema(request=PasswordChangeSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        response = Response(status=status.HTTP_204_NO_CONTENT)
        if request.META.get("HTTP_AUTHORIZATION") and settings.AUTH_COOKIE_ACCESS not in request.COOKIES:
            return response
        return login_response(response, request.user)


@extend_schema(tags=["auth"])
class DataExportView(APIView):
    """GDPR: download all personal data as JSON."""

    permission_classes = (IsAuthenticated,)

    @extend_schema(responses={200: OpenApiTypes.OBJECT})
    def get(self, request):
        response = Response(services.export_user_data(request.user))
        response["Content-Disposition"] = 'attachment; filename="onlywheels-data.json"'
        return response


@extend_schema(tags=["auth"], responses={(200, "application/pdf"): OpenApiResponse(OpenApiTypes.BINARY)})
class DataExportPDFView(APIView):
    """GDPR: download a readable PDF copy of the user's personal data."""

    permission_classes = (IsAuthenticated,)

    def get(self, request):
        pdf = personal_data_pdf(services.export_user_data(request.user))
        response = HttpResponse(pdf, content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="onlywheels-data.pdf"'
        return response


@extend_schema(tags=["auth"])
class DeleteAccountView(APIView):
    """GDPR: erase personal data and log out. Orders are kept anonymised for accounting."""

    permission_classes = (IsAuthenticated,)
    throttle_classes = (ScopedRateThrottle,)
    throttle_scope = "auth"

    @extend_schema(request=DeleteAccountSerializer, responses={204: None})
    def post(self, request):
        serializer = DeleteAccountSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        services.delete_account(request.user)
        return clear_auth_cookies(Response(status=status.HTTP_204_NO_CONTENT))


@extend_schema(tags=["auth"])
class PasswordResetRequestView(PublicAuthView):
    @extend_schema(request=PasswordResetRequestSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.request_password_reset(serializer.validated_data["email"])
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["auth"])
class PasswordResetConfirmView(PublicAuthView):
    @extend_schema(request=PasswordResetConfirmSerializer, responses={204: None})
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.reset_password(**serializer.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["accounts"])
class AddressViewSet(viewsets.ModelViewSet):
    serializer_class = AddressSerializer
    permission_classes = (IsAuthenticated,)
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Address.objects.none()
        return Address.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
