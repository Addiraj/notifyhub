import os
from .base import Provider, ProviderResult, SkipDelivery
from ..services import config, request_json, render, ProviderTimeout

class BrevoProvider(Provider):
    def send(self, template, user, values):
        if not user.email:
            raise SkipDelivery("Recipient has no email address.")
        key, sender = config("BREVO_API_KEY", "BREVO_FROM_EMAIL")
        name = os.getenv("BREVO_FROM_NAME", "NotifyHub")
        data = request_json("POST", "https://api.brevo.com/v3/smtp/email", headers={"api-key": key}, json={"sender":{"email":sender,"name":name}, "to":[{"email":user.email}], "subject":render(template.title, template.variable_mapping, values), "textContent":render(template.body, template.variable_mapping, values)})
        if not data.get("messageId"):
            raise ProviderTimeout("Provider response lacks a message identifier; outcome is unknown.")
        return ProviderResult(str(data["messageId"]))
