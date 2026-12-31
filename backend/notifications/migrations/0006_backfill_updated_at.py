from django.db import migrations
from django.db.models import F

def backfill(apps, schema_editor):
    for name in ("Trigger", "NotificationTemplate"):
        model = apps.get_model("notifications", name)
        model.objects.filter(updated_at__isnull=True).update(updated_at=F("created_at"))

class Migration(migrations.Migration):
    dependencies = [("notifications", "0005_notificationtemplate_template_valid_channel")]
    operations = [migrations.RunPython(backfill, migrations.RunPython.noop)]
