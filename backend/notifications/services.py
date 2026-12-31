"""Event recording and provider calls. Never retry an ambiguous send automatically."""
import os
import logging
import re
import uuid
import requests
from django.utils import timezone
from django.conf import settings
from django.db import transaction
from .models import Trigger, NotificationTemplate, NotificationEvent, NotificationLog, UserProfile, WhatsAppRevision

logger = logging.getLogger(__name__)

class ProviderError(Exception):
    pass

class ProviderTimeout(ProviderError):
    pass

def config(*names):
    values = [os.getenv(name, "") for name in names]
    if not all(values):
        raise ProviderError("Provider is not configured.")
    return values

def graph_base():
    version, = config("WHATSAPP_GRAPH_API_VERSION")
    if not re.fullmatch(r"v[1-9][0-9]*\.[0-9]+", version):
        raise ProviderError("Invalid WhatsApp Graph API version.")
    return f"https://graph.facebook.com/{version}"

def request_json(method, url, **kwargs):
    try:
        response = requests.request(method, url, timeout=(3.05, 8), **kwargs)
        if response.status_code >= 500:
            raise ProviderTimeout("Provider returned a server error; outcome may be unknown.")
        if not response.ok:
            label = {400: "Provider rejected the request or recipient", 401: "Provider credentials are invalid or expired", 403: "Provider denied access", 429: "Provider rate limit reached"}.get(response.status_code, "Provider rejected the request")
            raise ProviderError(f"{label} (HTTP {response.status_code}).")
        return response.json()
    except requests.Timeout:
        raise ProviderTimeout("Provider timed out; outcome may be unknown.")
    except requests.RequestException:
        raise ProviderTimeout("Provider connection failed; outcome may be unknown.")
    except ValueError:
        raise ProviderTimeout("Provider response could not be interpreted; outcome may be unknown.")

def values_for(user, event_time):
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return {"name": user.get_full_name() or user.first_name or user.email, "email": user.email, "phone_number": profile.phone_number, "event_time": event_time.isoformat()}

def render(text, mapping, values):
    def replace(match):
        key = match.group(1)
        if key not in mapping:
            raise ProviderError("Template has an unmapped variable.")
        return str(values[mapping[key]])
    return re.sub(r"{{\s*([a-zA-Z_][a-zA-Z0-9_]*|[1-9][0-9]*)\s*}}", replace, text)

def mask(value):
    if not value:
        return ""
    if "@" in value:
        local, domain = value.split("@", 1)
        return (local[:1] + "***@" + domain)
    return "***" + value[-4:]

def deliver(template, user, event=None):
    from .providers import PROVIDERS, SkipDelivery
    profile, _ = UserProfile.objects.get_or_create(user=user)
    recipient = user.email if template.channel == "email" else profile.phone_number if template.channel == "whatsapp" else "browser"
    defaults = {"channel": template.channel, "masked_recipient": mask(recipient) if recipient != "browser" else "browser"}
    if event:
        log, created = NotificationLog.objects.get_or_create(event=event, template=template, defaults=defaults)
        if not created:
            return log  # Never replay a pending, unknown, failed, or accepted attempt automatically.
    else:
        log = NotificationLog.objects.create(event=None, test_id=uuid.uuid4(), template=template, **defaults)
    values = values_for(user, event.created_at if event else timezone.now())
    try:
        if event and (not event.trigger.enabled or not template.enabled):
            raise SkipDelivery("Trigger or channel is disabled.")
        if template.channel == "email" and not user.email:
            raise SkipDelivery("Recipient has no email address.")
        if template.channel == "whatsapp" and not profile.phone_number:
            raise SkipDelivery("Recipient has no phone number.")
        if template.channel == "whatsapp" and template.provider_status != "APPROVED":
            raise SkipDelivery("WhatsApp template is not approved.")
        if template.channel == "web_push" and not user.push_subscriptions.filter(active=True).exists():
            raise SkipDelivery("No active browser subscription is available.")
        # Validate placeholders in both real and mock modes.
        render(template.title, template.variable_mapping, values)
        render(template.body, template.variable_mapping, values)
        mode = os.getenv("NOTIFICATION_PROVIDER_MODE", "real").lower()
        if mode == "mock":
            if not settings.DEBUG:
                raise ProviderError("Mock mode is forbidden when DEBUG is false.")
            log.status = "mocked"
            log.error = "MOCK: no provider request was sent."
        elif mode == "real":
            log.attempt_count = 1
            result = PROVIDERS[template.channel]().send(template, user, values)
            log.status = "accepted"
            log.provider_message_id = result.message_id[:255]
        else:
            raise ProviderError("Invalid notification provider mode.")
    except SkipDelivery as exc:
        log.attempt_count = 0
        log.status = "skipped"
        log.error = str(exc)[:500]
    except ProviderTimeout as exc:
        log.status = "unknown"
        log.error = str(exc)[:500]
    except ProviderError as exc:
        log.status = "failed"
        log.error = str(exc)[:500]
    except Exception:
        logger.error("Unexpected notification processing failure for template %s", template.pk)
        log.status = "failed"
        log.error = "Notification processing failed."
    log.save(update_fields=["status", "provider_message_id", "error", "attempt_count", "updated_at"])
    return log

def create_event(user, slug):
    trigger = Trigger.objects.filter(slug=slug).first()
    if not trigger:
        return None
    event = NotificationEvent.objects.create(user=user, trigger=trigger, context={})
    return event

def dispatch_event(event):
    if event:
        try:
            for template in event.trigger.templates.all().order_by("pk"):
                try:
                    deliver(template, event.user, event)
                except Exception:
                    logger.error("Could not record or process a notification for event %s", event.pk)
        except Exception:
            logger.error("Could not load templates for event %s", event.pk)

def sync_whatsapp(template):
    if os.getenv("NOTIFICATION_PROVIDER_MODE", "real").lower() != "real":
        raise ProviderError("WhatsApp approval sync is unavailable in mock mode.")
    token, = config("WHATSAPP_ACCESS_TOKEN")
    if not template.provider_name:
        raise ProviderError("Submit this WhatsApp template before synchronizing.")
    if not template.provider_id:
        account, = config("WHATSAPP_BUSINESS_ACCOUNT_ID")
        result = request_json("GET", f"{graph_base()}/{account}/message_templates", headers={"Authorization": f"Bearer {token}"}, params={"name": template.provider_name, "fields": "id,name,status,language"})
        matches = [item for item in result.get("data", []) if item.get("name") == template.provider_name and item.get("language") == template.language]
        if len(matches) != 1 or not matches[0].get("id"):
            raise ProviderError("Template outcome is still unknown; do not resubmit automatically.")
        recovered_id = str(matches[0]["id"])
        updated = NotificationTemplate.objects.filter(pk=template.pk, provider_id="", provider_name=template.provider_name, language=template.language).update(provider_id=recovered_id, updated_at=timezone.now())
        if not updated:
            raise ProviderError("Template changed while synchronization was in progress.")
        template.provider_id = recovered_id
        template.revisions.filter(provider_name=template.provider_name, language=template.language).update(provider_id=recovered_id)
    data = request_json("GET", f"{graph_base()}/{template.provider_id}", headers={"Authorization": f"Bearer {token}"}, params={"fields": "id,name,status,language,rejected_reason"})
    if data.get("id") != template.provider_id or data.get("name") != template.provider_name or data.get("language") != template.language or not data.get("status"):
        raise ProviderError("Provider returned a mismatched template.")
    status = data["status"][:50]
    rejection = data.get("rejected_reason") or ""
    rejection = str(rejection)[:255] if re.fullmatch(r"[A-Za-z0-9_ -]{1,255}", str(rejection)) else ""
    updated = NotificationTemplate.objects.filter(pk=template.pk, provider_id=template.provider_id, provider_name=template.provider_name, language=template.language).update(provider_status=status, provider_rejection_reason=rejection, updated_at=timezone.now())
    if not updated:
        raise ProviderError("Template changed while synchronization was in progress.")
    template.revisions.filter(provider_id=template.provider_id).update(status=status, rejection_reason=rejection)
    template.refresh_from_db()
    return template

def submit_whatsapp(template):
    if os.getenv("NOTIFICATION_PROVIDER_MODE", "real").lower() != "real":
        raise ProviderError("WhatsApp submission is unavailable in mock mode.")
    token, account = config("WHATSAPP_ACCESS_TOKEN", "WHATSAPP_BUSINESS_ACCOUNT_ID")
    base = graph_base()
    keys = sorted(template.variable_mapping, key=lambda k: int(k) if k.isdigit() else 10**9)
    if keys != [str(i) for i in range(1, len(keys)+1)]:
        raise ProviderError("WhatsApp mappings require sequential numeric keys.")
    placeholders = set(re.findall(r"{{\s*(\d+)\s*}}", template.body))
    if placeholders != set(keys):
        raise ProviderError("WhatsApp body placeholders must match the mappings.")
    name = "notifyhub_" + uuid.uuid4().hex[:20]
    body = {"type": "BODY", "text": template.body}
    if len(template.body) > 1024 or not template.body.strip():
        raise ProviderError("WhatsApp body must be between 1 and 1024 characters.")
    if template.whatsapp_category not in ("UTILITY", "MARKETING"):
        raise ProviderError("Unsupported category for body-only WhatsApp template.")
    if set(template.whatsapp_examples) != set(keys) or any(not isinstance(template.whatsapp_examples[k], str) or not template.whatsapp_examples[k].strip() for k in keys):
        raise ProviderError("Supply a nonempty example for each WhatsApp parameter.")
    if keys:
        body["example"] = {"body_text": [[template.whatsapp_examples[k] for k in keys]]}
    # Record the stable name before the network call; a timeout must never create a blind resubmission.
    with transaction.atomic():
        locked = NotificationTemplate.objects.select_for_update().get(pk=template.pk)
        if locked.provider_name:
            raise ProviderError("This revision was already submitted or its outcome is unknown. Synchronize before retrying.")
        if locked.body != template.body or locked.language != template.language or locked.variable_mapping != template.variable_mapping or locked.whatsapp_examples != template.whatsapp_examples or locked.whatsapp_category != template.whatsapp_category:
            raise ProviderError("Template changed during submission. Reload it and try again.")
        locked.provider_name, locked.provider_status = name, "SUBMISSION_UNKNOWN"
        locked.save(update_fields=["provider_name", "provider_status", "updated_at"])
        revision = WhatsAppRevision.objects.create(template=locked, provider_name=name, status=locked.provider_status, body=locked.body, language=locked.language, category=locked.whatsapp_category, variable_mapping=locked.variable_mapping, examples=locked.whatsapp_examples)
    data = request_json("POST", f"{base}/{account}/message_templates", headers={"Authorization": f"Bearer {token}"}, json={"name": name, "language": template.language, "category": template.whatsapp_category, "components": [body]})
    if not data.get("id") or not data.get("status"):
        raise ProviderTimeout("Template submission response is incomplete; synchronize before retrying.")
    provider_id, status = str(data["id"]), str(data["status"])
    revision.provider_id, revision.status = provider_id, status
    revision.save(update_fields=["provider_id", "status"])
    updated = NotificationTemplate.objects.filter(pk=template.pk, provider_name=name, body=template.body, language=template.language).update(provider_id=provider_id, provider_status=status, updated_at=timezone.now())
    if not updated:
        raise ProviderError("Template changed while submission was in progress; the submitted revision was retained.")
    template.refresh_from_db()
    return template
