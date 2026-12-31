from datetime import timedelta
from django.utils import timezone
from rest_framework_simplejwt.authentication import JWTAuthentication
from .models import UserProfile

class ActivityJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        if result:
            user, _ = result
            now = timezone.now()
            profile, _ = UserProfile.objects.get_or_create(user=user)
            if not profile.last_activity or profile.last_activity < now - timedelta(minutes=1):
                UserProfile.objects.filter(pk=profile.pk).update(last_activity=now)
        return result


from drf_spectacular.extensions import OpenApiAuthenticationExtension

class ActivityJWTScheme(OpenApiAuthenticationExtension):
    target_class = "notifications.authentication.ActivityJWTAuthentication"
    name = "jwtAuth"
    def get_security_definition(self, auto_schema):
        return {"type": "http", "scheme": "bearer", "bearerFormat": "JWT"}
