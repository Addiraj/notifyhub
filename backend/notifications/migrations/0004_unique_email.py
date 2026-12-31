from django.db import migrations

class Migration(migrations.Migration):
    dependencies = [("notifications", "0003_notificationevent_notificationtemplate_created_at_and_more")]
    operations = [migrations.RunSQL("CREATE UNIQUE INDEX notifyhub_user_email_ci ON auth_user (LOWER(email)) WHERE email <> ''", "DROP INDEX notifyhub_user_email_ci")]
