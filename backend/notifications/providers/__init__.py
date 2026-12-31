from .base import Provider, ProviderResult, SkipDelivery
from .brevo import BrevoProvider
from .whatsapp import WhatsAppProvider
from .onesignal import OneSignalProvider

PROVIDERS = {"email": BrevoProvider, "whatsapp": WhatsAppProvider, "web_push": OneSignalProvider}
