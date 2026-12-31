import re
from urllib.parse import urlsplit
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from .models import Trigger, NotificationTemplate, NotificationLog, PushSubscription, UserProfile

User = get_user_model()

class RegistrationSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    name = serializers.CharField(max_length=150)
    phone_number = serializers.CharField(max_length=20, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(username=value).exists() or User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value
    def validate_phone_number(self, value):
        if value and not re.fullmatch(r"\+[1-9]\d{7,14}", value):
            raise serializers.ValidationError("Use E.164 format, for example +15551234567.")
        return value
    def validate(self, attrs):
        candidate = User(username=attrs["email"], email=attrs["email"], first_name=attrs["name"])
        try:
            validate_password(attrs["password"], candidate)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)})
        return attrs
    def to_representation(self, instance):
        return UserSerializer(instance).data
    def create(self, data):
        phone = data.pop("phone_number", "")
        name = data.pop("name")
        user = User.objects.create_user(username=data["email"], email=data["email"], first_name=name, password=data["password"])
        UserProfile.objects.create(user=user, phone_number=phone)
        return user

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)

class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(write_only=True)

class UserSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="first_name", read_only=True)
    phone_number = serializers.CharField(source="profile.phone_number", read_only=True, default="")
    last_activity = serializers.DateTimeField(source="profile.last_activity", read_only=True, default=None)
    class Meta:
        model = User
        fields = ["id", "email", "name", "phone_number", "is_staff", "last_login", "last_activity"]
        read_only_fields = fields

class TriggerSerializer(serializers.ModelSerializer):
    class Meta:
        model = Trigger
        fields = "__all__"
        read_only_fields = ["created_at", "updated_at"]

class TemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationTemplate
        fields = "__all__"
        read_only_fields = ["created_at", "updated_at", "provider_id", "provider_status", "provider_name", "provider_rejection_reason"]
    def validate_variable_mapping(self, value):
        allowed = {"name", "email", "phone_number", "event_time"}
        if not isinstance(value, dict) or any(not isinstance(k, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*|[1-9][0-9]*", k) or not isinstance(v, str) or v not in allowed for k,v in value.items()):
            raise serializers.ValidationError("Map placeholder names to name, email, phone_number, or event_time.")
        return value
    def validate(self, attrs):
        channel = attrs.get("channel", getattr(self.instance, "channel", None))
        title = attrs.get("title", getattr(self.instance, "title", ""))
        body = attrs.get("body", getattr(self.instance, "body", ""))
        mapping = attrs.get("variable_mapping", getattr(self.instance, "variable_mapping", {}))
        placeholder_pattern = r"{{\s*([A-Za-z_][A-Za-z0-9_]*|[1-9][0-9]*)\s*}}"
        placeholders = set(re.findall(placeholder_pattern, f"{title}\n{body}"))
        remaining = re.sub(placeholder_pattern, "", f"{title}\n{body}")
        if "{{" in remaining or "}}" in remaining:
            raise serializers.ValidationError({"body": "Invalid template placeholder syntax."})
        if not placeholders.issubset(mapping):
            raise serializers.ValidationError({"variable_mapping": "Map every placeholder to an allowed user value."})
        if channel == "whatsapp" and any(not key.isdigit() for key in placeholders):
            raise serializers.ValidationError({"body": "WhatsApp placeholders must be sequential numbers such as {{1}}."})
        if channel in ("email", "web_push") and not title.strip():
            raise serializers.ValidationError({"title": "A subject or title is required."})
        url = attrs.get("destination_url", getattr(self.instance, "destination_url", ""))
        if url and (channel != "web_push" or urlsplit(url).scheme != "https" or urlsplit(url).username or urlsplit(url).password):
            raise serializers.ValidationError({"destination_url": "Web push destinations must be HTTPS."})
        category = attrs.get("whatsapp_category", getattr(self.instance, "whatsapp_category", "UTILITY"))
        if category not in ("UTILITY", "MARKETING"):
            raise serializers.ValidationError({"whatsapp_category": "Choose UTILITY or MARKETING for body-only templates."})
        examples = attrs.get("whatsapp_examples", getattr(self.instance, "whatsapp_examples", {}))
        if not isinstance(examples, dict) or any(not isinstance(k, str) or not isinstance(v, str) or not v.strip() for k,v in examples.items()):
            raise serializers.ValidationError({"whatsapp_examples": "Examples must map parameter numbers to nonempty text."})
        return attrs
    def update(self, instance, validated_data):
        if instance.channel == "whatsapp" and any(k in validated_data and validated_data[k] != getattr(instance, k) for k in ("body", "language", "variable_mapping", "channel", "whatsapp_category", "whatsapp_examples")):
            instance.provider_id = instance.provider_name = instance.provider_status = instance.provider_rejection_reason = ""
        return super().update(instance, validated_data)

class SubscriptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PushSubscription
        fields = ["id", "subscription_id", "active", "created_at", "updated_at"]
        read_only_fields = ["id", "active", "created_at", "updated_at"]
        extra_kwargs = {"subscription_id": {"validators": []}}

class LogSerializer(serializers.ModelSerializer):
    trigger_name = serializers.CharField(source="template.trigger.name", read_only=True)
    class Meta:
        model = NotificationLog
        fields = "__all__"
        read_only_fields = ["id", "event", "test_id", "template", "channel", "masked_recipient", "status", "provider_message_id", "error", "attempt_count", "created_at", "updated_at"]

class TestSendSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(min_value=1)

class HealthSerializer(serializers.Serializer):
    status = serializers.CharField()
    database = serializers.CharField(required=False)

class ProviderConfigurationSerializer(serializers.Serializer):
    configured = serializers.BooleanField()
    connectivity = serializers.CharField()
    identity_verification_enabled = serializers.BooleanField(required=False)

class ProviderStatusSerializer(serializers.Serializer):
    whatsapp = ProviderConfigurationSerializer()
    email = ProviderConfigurationSerializer()
    web_push = ProviderConfigurationSerializer()
    mode = serializers.CharField()

class IdentitySerializer(serializers.Serializer):
    app_id = serializers.CharField()
    external_id = serializers.UUIDField()
    token = serializers.CharField()

class TokenResponseSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    user = UserSerializer()
