import os
from django.contrib.auth import authenticate, get_user_model
from django.db import DatabaseError, IntegrityError, connection, transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, mixins, permissions, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError, APIException
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import AnonRateThrottle, UserRateThrottle, ScopedRateThrottle
from rest_framework_simplejwt.views import TokenRefreshView
from drf_spectacular.utils import extend_schema
from rest_framework_simplejwt.exceptions import TokenError, InvalidToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from .models import Trigger, NotificationTemplate, NotificationLog, PushSubscription, UserProfile
from .serializers import RegistrationSerializer, LoginSerializer, LogoutSerializer, UserSerializer, TriggerSerializer, TemplateSerializer, LogSerializer, SubscriptionSerializer, TestSendSerializer, HealthSerializer, IdentitySerializer, TokenResponseSerializer, ProviderStatusSerializer
from .services import create_event, dispatch_event, deliver, sync_whatsapp, submit_whatsapp, config, request_json, ProviderError

class SensitiveRateThrottle(ScopedRateThrottle):
    def get_ident(self, request):
        # REMOTE_ADDR cannot be chosen through an untrusted forwarded header.
        return request.META.get("REMOTE_ADDR", "")

class ServiceUnavailable(APIException):
    status_code = 503
    default_detail = "Provider unavailable."

@extend_schema(responses={201: UserSerializer})
class RegisterView(generics.CreateAPIView):
    serializer_class = RegistrationSerializer
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = [AnonRateThrottle, SensitiveRateThrottle]
    throttle_scope = "register"
    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            raise ValidationError({"email": ["An account with this email already exists."]})

class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    serializer_class = LoginSerializer
    throttle_classes = [AnonRateThrottle, SensitiveRateThrottle]
    throttle_scope = "login"
    @extend_schema(request=LoginSerializer, responses=TokenResponseSerializer)
    def post(self, request):
        serializer = self.serializer_class(data=request.data); serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"].strip().lower()
        existing = get_user_model().objects.filter(email__iexact=email).first()
        user = authenticate(request, username=existing.username if existing else email, password=serializer.validated_data["password"])
        if not user:
            raise ValidationError({"detail": "Invalid credentials."})
        now = timezone.now()
        user.last_login = now; user.save(update_fields=["last_login"])
        profile, _ = UserProfile.objects.get_or_create(user=user)
        profile.last_activity = now; profile.save(update_fields=["last_activity"])
        refresh = RefreshToken.for_user(user)
        event = create_event(user, "login")
        dispatch_event(event)
        return Response({"access": str(refresh.access_token), "refresh": str(refresh), "user": UserSerializer(user).data})

class LimitedTokenRefreshView(TokenRefreshView):
    throttle_classes = [AnonRateThrottle, SensitiveRateThrottle]
    throttle_scope = "refresh"

    def post(self, request, *args, **kwargs):
        if not hasattr(request.data, "get"):
            return super().post(request, *args, **kwargs)
        raw = request.data.get("refresh")
        if not isinstance(raw, str):
            return super().post(request, *args, **kwargs)
        try:
            token = RefreshToken(raw)
        except TokenError:
            return super().post(request, *args, **kwargs)
        # Serialize rotation and logout for this token. The parent serializer
        # revalidates blacklist state after acquiring the database lock.
        with transaction.atomic():
            outstanding = OutstandingToken.objects.select_for_update().filter(jti=token["jti"]).first()
            if outstanding is None:
                raise InvalidToken("Token is invalid or no longer outstanding.")
            return super().post(request, *args, **kwargs)

class LogoutView(APIView):
    serializer_class = LogoutSerializer
    @extend_schema(request=LogoutSerializer, responses={204: None})
    def post(self, request):
        serializer = self.serializer_class(data=request.data); serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            if str(token.get("user_id")) != str(request.user.pk):
                raise TokenError("Wrong user")
            with transaction.atomic():
                outstanding = OutstandingToken.objects.select_for_update().get(jti=token["jti"], user=request.user)
                if BlacklistedToken.objects.filter(token=outstanding).exists():
                    raise TokenError("Already logged out")
                BlacklistedToken.objects.create(token=outstanding)
                event = create_event(request.user, "logout")
        except (TokenError, OutstandingToken.DoesNotExist, IntegrityError):
            raise ValidationError({"refresh": ["Invalid or already revoked refresh token."]})
        dispatch_event(event)
        return Response(status=status.HTTP_204_NO_CONTENT)

class MeView(generics.RetrieveAPIView):
    serializer_class = UserSerializer
    def get_object(self):
        profile, _ = UserProfile.objects.get_or_create(user=self.request.user)
        profile.last_activity = timezone.now(); profile.save(update_fields=["last_activity"])
        return self.request.user

class AdminViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAdminUser]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

class TriggerViewSet(AdminViewSet):
    queryset = Trigger.objects.all().order_by("id")
    serializer_class = TriggerSerializer
    def get_queryset(self):
        qs = super().get_queryset()
        active = self.request.query_params.get("enabled")
        if active in ("true", "false"):
            qs = qs.filter(enabled=active == "true")
        return qs

class TemplateViewSet(AdminViewSet):
    throttle_scope = None
    queryset = NotificationTemplate.objects.select_related("trigger").all().order_by("id")
    serializer_class = TemplateSerializer
    def get_queryset(self):
        qs = super().get_queryset()
        if self.request.query_params.get("channel"):
            qs = qs.filter(channel=self.request.query_params["channel"])
        if self.request.query_params.get("trigger", "").isdigit():
            qs = qs.filter(trigger_id=self.request.query_params["trigger"])
        return qs
    @extend_schema(request=TestSendSerializer, responses=LogSerializer)
    @action(detail=True, methods=["post"], url_path="test-send", throttle_classes=[UserRateThrottle, SensitiveRateThrottle], throttle_scope="test_send")
    def test_send(self, request, pk=None):
        template = self.get_object()
        serializer = TestSendSerializer(data=request.data); serializer.is_valid(raise_exception=True)
        allowed = {value.strip() for value in os.getenv("NOTIFYHUB_TEST_RECIPIENT_USER_IDS", "").split(",") if value.strip().isdigit()}
        if str(serializer.validated_data["user_id"]) != str(request.user.pk) and str(serializer.validated_data["user_id"]) not in allowed:
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("Test recipients must be the administrator or explicitly allowlisted.")
        user = get_object_or_404(get_user_model(), pk=serializer.validated_data["user_id"], is_active=True)
        log = deliver(template, user)
        return Response(LogSerializer(log).data, status=200 if log.status in ("accepted", "mocked", "skipped") else 502)
    @extend_schema(request=None, responses=TemplateSerializer)
    @action(detail=True, methods=["post"], throttle_classes=[UserRateThrottle, SensitiveRateThrottle], throttle_scope="provider_admin")
    def sync(self, request, pk=None):
        template = self.get_object()
        if template.channel != "whatsapp":
            raise ValidationError({"channel": "Only WhatsApp templates require approval."})
        try: sync_whatsapp(template)
        except ProviderError as exc: raise ServiceUnavailable(str(exc))
        return Response(self.get_serializer(template).data)
    @extend_schema(request=None, responses=TemplateSerializer)
    @action(detail=True, methods=["post"], throttle_classes=[UserRateThrottle, SensitiveRateThrottle], throttle_scope="provider_admin")
    def submit(self, request, pk=None):
        template = self.get_object()
        if template.channel != "whatsapp":
            raise ValidationError({"channel": "Only WhatsApp templates can be submitted."})
        try: submit_whatsapp(template)
        except ProviderError as exc: raise ServiceUnavailable(str(exc))
        return Response(self.get_serializer(template).data)

class OneSignalIdentityView(APIView):
    @extend_schema(responses=IdentitySerializer)
    def get(self, request):
        import jwt
        from datetime import timedelta
        try:
            app_id, key = config("ONESIGNAL_APP_ID", "ONESIGNAL_IDENTITY_PRIVATE_KEY")
            profile, _ = UserProfile.objects.get_or_create(user=request.user)
            token = jwt.encode({"iss": app_id, "exp": timezone.now() + timedelta(minutes=30), "identity": {"external_id": str(profile.external_id)}}, key.replace("\\n", "\n"), algorithm="ES256")
        except (ProviderError, ValueError, TypeError, jwt.PyJWTError):
            raise ServiceUnavailable("OneSignal identity signing is not configured.")
        response = Response({"external_id": str(profile.external_id), "token": token, "app_id": app_id})
        response["Cache-Control"] = "no-store"
        return response

class SubscriptionViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = PushSubscription.objects.none()
    serializer_class = SubscriptionSerializer
    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.queryset
        return PushSubscription.objects.filter(user=self.request.user, active=True).order_by("id")
    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data); serializer.is_valid(raise_exception=True)
        # Mock mode never fabricates ownership or contacts the provider.
        if os.getenv("NOTIFICATION_PROVIDER_MODE", "real").lower() != "real":
            raise ServiceUnavailable("Subscription ownership verification is unavailable in mock mode.")
        # Ownership is only meaningful when OneSignal token identity verification is enabled.
        if os.getenv("ONESIGNAL_IDENTITY_VERIFICATION_ENABLED", "false").lower() != "true":
            raise ServiceUnavailable("OneSignal identity verification is not configured.")
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
        try:
            app_id, key = config("ONESIGNAL_APP_ID", "ONESIGNAL_REST_API_KEY")
            data = request_json("GET", f"https://api.onesignal.com/apps/{app_id}/users/by/external_id/{profile.external_id}", headers={"Authorization": f"Key {key}"})
        except ProviderError as exc: raise ServiceUnavailable(str(exc))
        subscription_id = str(serializer.validated_data["subscription_id"])
        matches = [s for s in data.get("subscriptions", []) if s.get("id") == subscription_id and s.get("type") in ("ChromePush", "FirefoxPush", "SafariPush", "EdgePush") and s.get("enabled") is True]
        if data.get("identity", {}).get("external_id") != str(profile.external_id) or not matches:
            raise ValidationError({"subscription_id": ["Subscription ownership could not be verified."]})
        try:
            with transaction.atomic():
                obj, created = PushSubscription.objects.select_for_update().get_or_create(subscription_id=subscription_id, defaults={"user": request.user})
                if obj.user_id != request.user.id or not obj.active:
                    obj.user = request.user
                    obj.active = True
                    obj.save(update_fields=["user", "active", "updated_at"])
        except IntegrityError:
            raise ValidationError({"subscription_id": ["Subscription is already registered."]})
        return Response(self.get_serializer(obj).data, status=201 if created else 200)
    def perform_destroy(self, instance):
        instance.active = False; instance.save(update_fields=["active", "updated_at"])

class LogViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LogSerializer
    permission_classes = [permissions.IsAdminUser]
    def get_queryset(self):
        qs = NotificationLog.objects.select_related("template__trigger", "event").order_by("-created_at")
        for key in ("status", "channel"):
            if self.request.query_params.get(key):
                qs = qs.filter(**{key:self.request.query_params[key]})
        return qs

@extend_schema(responses=ProviderStatusSerializer)
@api_view(["GET"])
@permission_classes([permissions.IsAdminUser])
def provider_status(request):
    requirements = {
        "whatsapp": ("WHATSAPP_ACCESS_TOKEN", "PHONE_NUMBER_ID", "WHATSAPP_BUSINESS_ACCOUNT_ID", "WHATSAPP_GRAPH_API_VERSION", "WHATSAPP_TEST_RECIPIENTS"),
        "email": ("BREVO_API_KEY", "BREVO_FROM_EMAIL", "BREVO_FROM_NAME"),
        "web_push": ("ONESIGNAL_APP_ID", "ONESIGNAL_REST_API_KEY", "ONESIGNAL_IDENTITY_PRIVATE_KEY"),
    }
    result = {name: {"configured": all(bool(os.getenv(key, "").strip()) for key in keys), "connectivity": "unverified"} for name, keys in requirements.items()}
    result["web_push"]["identity_verification_enabled"] = os.getenv("ONESIGNAL_IDENTITY_VERIFICATION_ENABLED", "false").lower() == "true"
    result["mode"] = os.getenv("NOTIFICATION_PROVIDER_MODE", "real").lower()
    return Response(result)

@extend_schema(responses=HealthSerializer)
@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def health(request):
    return Response({"status": "ok"})

@extend_schema(responses=HealthSerializer)
@api_view(["GET"])
@permission_classes([permissions.AllowAny])
def readiness(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        return Response({"status": "unavailable", "database": "unavailable"}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
    return Response({"status": "ok", "database": "ok"})
