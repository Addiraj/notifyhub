import os
from urllib.parse import urlsplit
from django.core.validators import URLValidator
from django.core.exceptions import ValidationError
from .base import Provider, ProviderResult, SkipDelivery
from ..services import config, request_json, render, ProviderError, ProviderTimeout

class OneSignalProvider(Provider):
    def send(self, template, user, values):
        profile = user.profile
        ids = [str(x) for x in user.push_subscriptions.filter(active=True).values_list("subscription_id", flat=True)]
        if not ids:
            raise SkipDelivery("No active browser subscription is available.")
        app_id, key = config("ONESIGNAL_APP_ID", "ONESIGNAL_REST_API_KEY")
        if os.getenv("ONESIGNAL_IDENTITY_VERIFICATION_ENABLED", "false").lower() != "true":
            raise ProviderError("OneSignal identity verification is not configured.")
        linked = request_json("GET", f"https://api.onesignal.com/apps/{app_id}/users/by/external_id/{profile.external_id}", headers={"Authorization":f"Key {key}"})
        if linked.get("identity", {}).get("external_id") != str(profile.external_id):
            raise ProviderError("Browser subscription ownership could not be verified.")
        valid = {s.get("id") for s in linked.get("subscriptions", []) if s.get("type") in ("ChromePush", "FirefoxPush", "SafariPush", "EdgePush") and s.get("enabled") is True}
        ids = [sid for sid in ids if sid in valid]
        if not ids:
            raise SkipDelivery("No eligible verified browser subscription is available.")
        payload = {"app_id":app_id, "include_subscription_ids":ids, "target_channel":"push", "isAnyWeb":True, "isAndroid":False, "isIos":False, "headings":{"en":render(template.title,template.variable_mapping,values)}, "contents":{"en":render(template.body,template.variable_mapping,values)}}
        if template.destination_url:
            try:
                URLValidator(schemes=["https"])(template.destination_url)
                parsed = urlsplit(template.destination_url)
                if parsed.username or parsed.password:
                    raise ValueError("Credentials in URL")
            except (ValidationError, ValueError):
                raise ProviderError("Web push destination must be a valid HTTPS URL.")
            payload["url"] = template.destination_url
        data = request_json("POST", "https://api.onesignal.com/notifications", headers={"Authorization":f"Key {key}"}, json=payload)
        if not data.get("id"):
            raise ProviderTimeout("Provider response lacks a message identifier; outcome is unknown.")
        return ProviderResult(str(data["id"]))
