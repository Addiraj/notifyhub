from django.contrib import admin
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from notifications.views import RegisterView, LoginView, LogoutView, MeView, TriggerViewSet, TemplateViewSet, SubscriptionViewSet, LogViewSet, OneSignalIdentityView, health, readiness, provider_status, LimitedTokenRefreshView

router = DefaultRouter()
router.register("triggers", TriggerViewSet, basename="trigger")
router.register("templates", TemplateViewSet, basename="template")
router.register("subscriptions", SubscriptionViewSet, basename="subscription")
router.register("logs", LogViewSet, basename="log")
urlpatterns = [path("admin/", admin.site.urls), path("api/health/", health), path("api/ready/", readiness), path("api/provider-status/", provider_status), path("api/auth/register/", RegisterView.as_view()), path("api/auth/login/", LoginView.as_view()), path("api/auth/logout/", LogoutView.as_view()), path("api/auth/refresh/", LimitedTokenRefreshView.as_view()), path("api/auth/me/", MeView.as_view()), path("api/push/identity/", OneSignalIdentityView.as_view()), path("api/schema/", SpectacularAPIView.as_view(), name="schema"), path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema")), path("api/", include(router.urls))]
