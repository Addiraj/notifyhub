import os
from .base import Provider, ProviderResult, SkipDelivery
from ..services import config, request_json, ProviderError, ProviderTimeout, graph_base

class WhatsAppProvider(Provider):
    def send(self, template, user, values):
        phone = values["phone_number"]
        if not phone:
            raise SkipDelivery("Recipient has no phone number.")
        if template.provider_status != "APPROVED" or not template.provider_name:
            raise SkipDelivery("WhatsApp template is not approved.")
        token, phone_id, allowlist = config("WHATSAPP_ACCESS_TOKEN", "PHONE_NUMBER_ID", "WHATSAPP_TEST_RECIPIENTS")
        if phone not in {x.strip() for x in allowlist.split(",")}:
            raise SkipDelivery("Recipient is not in the configured sandbox allowlist.")
        keys = sorted(template.variable_mapping, key=lambda k: int(k) if k.isdigit() else 10**9)
        if keys != [str(i) for i in range(1, len(keys)+1)]:
            raise ProviderError("WhatsApp variable mappings must use sequential numeric keys.")
        payload = {"name":template.provider_name, "language":{"code":template.language}}
        if keys:
            payload["components"] = [{"type":"body", "parameters":[{"type":"text", "text":str(values[template.variable_mapping[k]])} for k in keys]}]
        data = request_json("POST", f"{graph_base()}/{phone_id}/messages", headers={"Authorization":f"Bearer {token}"}, json={"messaging_product":"whatsapp", "to":phone, "type":"template", "template":payload})
        identifier = (data.get("messages") or [{}])[0].get("id")
        if not identifier:
            raise ProviderTimeout("Provider response lacks a message identifier; outcome is unknown.")
        return ProviderResult(str(identifier))
