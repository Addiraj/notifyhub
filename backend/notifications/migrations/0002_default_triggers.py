from django.db import migrations

def seed(apps, schema_editor):
    Trigger = apps.get_model("notifications", "Trigger")
    for slug, name in (("login", "Login"), ("logout", "Logout")):
        Trigger.objects.get_or_create(slug=slug, defaults={"name": name})

class Migration(migrations.Migration):
    dependencies = [("notifications", "0001_initial")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
