from django.core.management.base import BaseCommand
from notifications.models import Trigger, NotificationTemplate

class Command(BaseCommand):
    help = "Create default trigger definitions and optional disabled example templates."
    def add_arguments(self, parser):
        parser.add_argument("--examples", action="store_true")
    def handle(self, *args, **options):
        for slug, name in (("login", "Login"), ("logout", "Logout")):
            trigger, _ = Trigger.objects.get_or_create(slug=slug, defaults={"name": name})
            if options["examples"]:
                for channel, label in NotificationTemplate.Channel.choices:
                    NotificationTemplate.objects.get_or_create(trigger=trigger, channel=channel, defaults={"name": f"{name} {label}", "title": f"{name} notification", "body": f"Hello {{{{1}}}}, {name.lower()} was successful." if channel == "whatsapp" else f"Hello {{{{name}}}}, {name.lower()} was successful.", "variable_mapping": {"1": "name"} if channel == "whatsapp" else {"name": "name"}, "enabled": False})
        self.stdout.write(self.style.SUCCESS("Default definitions are present."))
