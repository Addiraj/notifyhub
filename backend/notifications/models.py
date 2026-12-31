from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone
import uuid

class Trigger(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    def __str__(self):
        return self.name

class NotificationTemplate(models.Model):
    class Channel(models.TextChoices):
        WHATSAPP = "whatsapp", "WhatsApp"
        EMAIL = "email", "Email"
        WEB_PUSH = "web_push", "Web Push"
    trigger = models.ForeignKey(Trigger, on_delete=models.CASCADE, related_name="templates")
    name = models.CharField(max_length=120, default="Template")
    channel = models.CharField(max_length=16, choices=Channel.choices)
    enabled = models.BooleanField(default=False)
    title = models.CharField(max_length=255, blank=True)
    body = models.TextField()
    variable_mapping = models.JSONField(default=dict, blank=True)
    provider_name = models.CharField(max_length=255, blank=True)
    provider_id = models.CharField(max_length=255, blank=True)
    provider_status = models.CharField(max_length=50, blank=True)
    language = models.CharField(max_length=20, default="en_US")
    whatsapp_category = models.CharField(max_length=20, default="UTILITY")
    whatsapp_examples = models.JSONField(default=dict, blank=True)
    provider_rejection_reason = models.CharField(max_length=255, blank=True)
    destination_url = models.URLField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True, null=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["trigger", "channel"], name="unique_trigger_channel"), models.CheckConstraint(check=Q(channel__in=["whatsapp", "email", "web_push"]), name="template_valid_channel")]

class DeliveryAttempt(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    trigger = models.ForeignKey(Trigger, on_delete=models.PROTECT)
    template = models.ForeignKey(NotificationTemplate, on_delete=models.SET_NULL, null=True)
    channel = models.CharField(max_length=16, choices=NotificationTemplate.Channel.choices)
    status = models.CharField(max_length=32, default="pending")
    provider_id = models.CharField(max_length=255, blank=True)
    error = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    phone_number = models.CharField(max_length=20, blank=True)
    last_activity = models.DateTimeField(null=True, blank=True)
    external_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

class PushSubscription(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    subscription_id = models.UUIDField(unique=True)
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

class NotificationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="notification_events")
    trigger = models.ForeignKey(Trigger, on_delete=models.PROTECT, related_name="events")
    context = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

class NotificationLog(models.Model):
    event = models.ForeignKey(NotificationEvent, on_delete=models.PROTECT, related_name="logs", null=True, blank=True)
    test_id = models.UUIDField(null=True, blank=True)
    template = models.ForeignKey(NotificationTemplate, on_delete=models.PROTECT, related_name="logs")
    channel = models.CharField(max_length=16, choices=NotificationTemplate.Channel.choices)
    masked_recipient = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=32, default="pending", db_index=True)
    provider_message_id = models.CharField(max_length=255, blank=True)
    error = models.CharField(max_length=500, blank=True)
    attempt_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        constraints = [models.CheckConstraint(check=(Q(event__isnull=False, test_id__isnull=True) | Q(event__isnull=True, test_id__isnull=False)), name="log_event_xor_test"), models.UniqueConstraint(fields=["event", "template"], condition=Q(event__isnull=False), name="one_event_template_log")]
        indexes = [models.Index(fields=["channel", "status", "created_at"], name="log_channel_status_date")]

class WhatsAppRevision(models.Model):
    template = models.ForeignKey(NotificationTemplate, on_delete=models.PROTECT, related_name="revisions")
    provider_name = models.CharField(max_length=255)
    provider_id = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=50, default="DRAFT")
    body = models.TextField()
    language = models.CharField(max_length=20, default="en_US")
    category = models.CharField(max_length=20, default="UTILITY")
    variable_mapping = models.JSONField(default=dict)
    examples = models.JSONField(default=dict)
    rejection_reason = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    class Meta:
        constraints = [models.UniqueConstraint(fields=["provider_name", "language"], name="wa_name_language_unique")]
