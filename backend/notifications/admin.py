from django.contrib import admin
from .models import Trigger, NotificationTemplate, DeliveryAttempt

admin.site.register([Trigger, DeliveryAttempt])

@admin.register(NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    # All edits must pass the API's approval invalidation and validation.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
