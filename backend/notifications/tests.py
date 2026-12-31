from django.db import IntegrityError, transaction
from django.test import TestCase
from .models import Trigger, NotificationTemplate

class DomainTests(TestCase):
    def test_django_admin_cannot_bypass_template_validation(self):
        from django.contrib import admin
        model_admin = admin.site._registry[NotificationTemplate]
        self.assertFalse(model_admin.has_add_permission(None))
        self.assertFalse(model_admin.has_change_permission(None))
        self.assertFalse(model_admin.has_delete_permission(None))

    def test_default_triggers_exist(self):
        self.assertEqual(set(Trigger.objects.values_list("slug", flat=True)), {"login", "logout"})

    def test_one_template_per_trigger_channel(self):
        trigger = Trigger.objects.get(slug="login")
        NotificationTemplate.objects.create(trigger=trigger, channel="email", body="First")
        with self.assertRaises(IntegrityError), transaction.atomic():
            NotificationTemplate.objects.create(trigger=trigger, channel="email", body="Second")
        NotificationTemplate.objects.create(trigger=trigger, channel="web_push", body="Allowed")


from django.test import TransactionTestCase, skipUnlessDBFeature

class RefreshConcurrencyTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_only_one_simultaneous_refresh_can_rotate_a_token(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.contrib.auth import get_user_model
        from django.core.cache import cache
        from django.db import close_old_connections, connections
        from rest_framework.test import APIClient
        from rest_framework_simplejwt.tokens import RefreshToken

        cache.clear()
        user = get_user_model().objects.create_user(username="refresh-race@example.test", email="refresh-race@example.test")
        refresh = str(RefreshToken.for_user(user))
        barrier = Barrier(2)
        def rotate():
            close_old_connections()
            try:
                client = APIClient()
                barrier.wait(timeout=10)
                return client.post("/api/auth/refresh/", {"refresh":refresh}, format="json").status_code
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = list(pool.map(lambda _: rotate(), range(2)))
        self.assertEqual(sorted(statuses), [200, 401])


from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APITestCase
from .models import NotificationEvent, NotificationLog, PushSubscription, UserProfile

class ApiTests(APITestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.user = get_user_model().objects.create_user(username="user@example.com", email="user@example.com", password="Correct-pass-482!")
        self.admin = get_user_model().objects.create_user(username="admin@example.com", email="admin@example.com", password="Correct-pass-482!", is_staff=True)
    def login(self, email="user@example.com", password="Correct-pass-482!"):
        return self.client.post("/api/auth/login/", {"email": email, "password": password}, format="json")
    def test_registration_hashes_password_and_rejects_duplicate_case(self):
        response = self.client.post("/api/auth/register/", {"email":"New@Example.com", "name":"New Person", "phone_number":"+15551234567", "password":"Another-Strong-782!"}, format="json")
        self.assertEqual(response.status_code, 201, response.data)
        user = get_user_model().objects.get(username="new@example.com")
        self.assertTrue(user.check_password("Another-Strong-782!")); self.assertNotEqual(user.password, "Another-Strong-782!")
        self.assertEqual(self.client.post("/api/auth/register/", {"email":"NEW@example.com", "name":"N", "password":"Another-Strong-782!"}, format="json").status_code, 400)
    def test_weak_password_and_invalid_phone(self):
        self.assertEqual(self.client.post("/api/auth/register/", {"email":"a@example.com", "name":"A", "phone_number":"123", "password":"1"}, format="json").status_code, 400)
    def test_login_and_logout_event_once_and_revokes_refresh(self):
        self.assertEqual(self.login(password="incorrect").status_code, 400)
        self.assertEqual(NotificationEvent.objects.count(), 0)
        response = self.login(); self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(NotificationEvent.objects.filter(trigger__slug="login").count(), 1)
        refresh = response.data["refresh"]
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + response.data["access"])
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh":refresh}, format="json").status_code, 204)
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh":refresh}, format="json").status_code, 400)
        self.assertEqual(NotificationEvent.objects.filter(trigger__slug="logout").count(), 1)
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh":refresh}, format="json").status_code, 401)
    def test_logout_rejects_other_users_token(self):
        user_tokens = self.login().data
        admin_tokens = self.login("admin@example.com").data
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + user_tokens["access"])
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh":admin_tokens["refresh"]}, format="json").status_code, 400)
        self.assertEqual(NotificationEvent.objects.filter(trigger__slug="logout").count(), 0)
    def test_permissions_and_crud_validation(self):
        self.client.force_authenticate(user=self.user)
        for url in ["/api/triggers/", "/api/templates/", "/api/logs/"]:
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post("/api/triggers/", {"slug":"foo", "name":"Foo"}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/provider-status/").status_code, 403)
        self.client.force_authenticate(user=self.admin)
        trigger = self.client.post("/api/triggers/", {"slug":"order", "name":"Order"}, format="json")
        self.assertEqual(trigger.status_code, 201, trigger.data)
        payload = {"trigger":trigger.data["id"], "channel":"email", "name":"Order email", "title":"Hi", "body":"Hello {{name}}", "variable_mapping":{"name":"name"}}
        response = self.client.post("/api/templates/", payload, format="json"); self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(self.client.post("/api/templates/", payload, format="json").status_code, 400)
        self.assertEqual(self.client.patch(f"/api/templates/{response.data['id']}/", {"enabled":True}, format="json").status_code, 200)
        payload.update(channel="web_push", variable_mapping={"name":"password"})
        self.assertEqual(self.client.post("/api/templates/", payload, format="json").status_code, 400)

    def test_provider_status_reports_presence_only(self):
        self.client.force_authenticate(user=self.admin)
        with patch.dict("os.environ", {"BREVO_API_KEY":"secret-test-value", "BREVO_FROM_EMAIL":"sender@example.com", "BREVO_FROM_NAME":"Test"}):
            response = self.client.get("/api/provider-status/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["email"]["configured"])
        self.assertEqual(response.data["email"]["connectivity"], "unverified")
        self.assertNotIn("secret-test-value", str(response.data))
    def test_subscriptions_are_scoped_and_cannot_be_claimed_unverified(self):
        import uuid
        other = PushSubscription.objects.create(user=self.admin, subscription_id=uuid.uuid4())
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.delete(f"/api/subscriptions/{other.id}/").status_code, 404)
        with patch.dict("os.environ", {"ONESIGNAL_IDENTITY_VERIFICATION_ENABLED":"false"}):
            self.assertEqual(self.client.post("/api/subscriptions/", {"subscription_id":str(uuid.uuid4())}, format="json").status_code, 503)
        other.refresh_from_db(); self.assertTrue(other.active)
    def test_provider_failure_does_not_stop_other_channel(self):
        trigger = Trigger.objects.get(slug="login")
        for channel in ("email", "web_push"):
            NotificationTemplate.objects.create(trigger=trigger, channel=channel, title="Hello", body="Hello", enabled=True)
        with patch.dict("os.environ", {"BREVO_API_KEY":"", "ONESIGNAL_APP_ID":""}):
            self.assertEqual(self.login().status_code, 200)
        self.assertEqual(NotificationLog.objects.filter(event__trigger=trigger, status="failed").count(), 1)
        self.assertEqual(NotificationLog.objects.filter(event__trigger=trigger, status="skipped").count(), 1)
    def test_seed_is_idempotent(self):
        call_command("seed_notifications", "--examples", verbosity=0)
        call_command("seed_notifications", "--examples", verbosity=0)
        self.assertEqual(NotificationTemplate.objects.count(), 6)
        self.assertEqual(Trigger.objects.filter(slug__in=["login","logout"]).count(), 2)

    def test_refresh_rejects_non_object_payload(self):
        self.assertEqual(self.client.post("/api/auth/refresh/", [], format="json").status_code, 400)

    def test_refresh_rotation_revokes_old_refresh(self):
        original = self.login().data["refresh"]
        result = self.client.post("/api/auth/refresh/", {"refresh": original}, format="json")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": original}, format="json").status_code, 401)
        self.assertIn("refresh", result.data)

    def test_template_test_send_and_approval_actions_forbidden_to_user(self):
        item = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="whatsapp", name="Test", body="Hello")
        self.client.force_authenticate(user=self.user)
        for action in ("test-send", "sync", "submit"):
            self.assertEqual(self.client.post(f"/api/templates/{item.pk}/{action}/", {"user_id":self.user.pk}, format="json").status_code, 403)

    def test_test_send_limits_recipients_and_rate(self):
        from django.test import override_settings
        item = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="email", title="Hi", body="Hello")
        self.client.force_authenticate(user=self.admin)
        with patch.dict("os.environ", {"NOTIFICATION_PROVIDER_MODE":"mock", "NOTIFYHUB_TEST_RECIPIENT_USER_IDS":""}), override_settings(DEBUG=True):
            self.assertEqual(self.client.post(f"/api/templates/{item.pk}/test-send/", {"user_id":self.user.pk}, format="json").status_code,403)
            for _ in range(4):
                self.assertEqual(self.client.post(f"/api/templates/{item.pk}/test-send/", {"user_id":self.admin.pk}, format="json").status_code,200)
            self.assertEqual(self.client.post(f"/api/templates/{item.pk}/test-send/", {"user_id":self.admin.pk}, format="json").status_code,429)

    def test_explicitly_allowlisted_test_recipient(self):
        from django.test import override_settings
        item = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="email", title="Hi", body="Hello")
        self.client.force_authenticate(user=self.admin)
        with patch.dict("os.environ", {"NOTIFICATION_PROVIDER_MODE":"mock", "NOTIFYHUB_TEST_RECIPIENT_USER_IDS":str(self.user.pk)}), override_settings(DEBUG=True):
            result=self.client.post(f"/api/templates/{item.pk}/test-send/", {"user_id":self.user.pk}, format="json")
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.data["status"],"mocked")

    def test_registration_is_rate_limited(self):
        for attempt in range(5):
            self.assertEqual(self.client.post("/api/auth/register/", {}, format="json", HTTP_X_FORWARDED_FOR=f"192.0.2.{attempt+1}").status_code,400)
        self.assertEqual(self.client.post("/api/auth/register/", {}, format="json", HTTP_X_FORWARDED_FOR="192.0.2.99").status_code,429)

    def test_non_admin_cannot_retrieve_another_users_log(self):
        import uuid
        item = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="email", title="Hi", body="Hello")
        log = NotificationLog.objects.create(template=item, test_id=uuid.uuid4(), channel="email", status="skipped")
        self.client.force_authenticate(user=self.user)
        self.assertEqual(self.client.get(f"/api/logs/{log.pk}/").status_code,403)

    def test_provider_acceptance_and_safe_timeout_are_logged(self):
        from .services import deliver
        import requests
        template = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="email", name="Mail", title="Hello {{name}}", body="Hi", variable_mapping={"name":"name"})
        with patch.dict("os.environ", {"BREVO_API_KEY":"secret", "BREVO_FROM_EMAIL":"sender@example.com"}), patch("notifications.services.requests.request") as mock:
            mock.return_value.ok = True; mock.return_value.status_code = 200; mock.return_value.json.return_value = {"messageId":"provider-123"}
            log = deliver(template, self.user)
            self.assertEqual((log.status, log.provider_message_id), ("accepted", "provider-123"))
            self.assertNotIn("user@", log.masked_recipient)
            mock.side_effect = requests.Timeout("sensitive secret")
            log = deliver(template, self.user)
            self.assertEqual(log.status, "unknown")
            self.assertNotIn("secret", log.error)

    def test_api_logs_and_event_when_disabled(self):
        trigger = Trigger.objects.get(slug="login"); trigger.enabled = False; trigger.save()
        self.assertEqual(self.login().status_code, 200)
        self.assertTrue(NotificationEvent.objects.filter(trigger=trigger).exists())
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.get("/api/logs/").status_code, 200)

    def test_whatsapp_content_edit_invalidates_approval(self):
        item = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="logout"), channel="whatsapp", name="wa", body="old", provider_id="123", provider_status="APPROVED", provider_name="approved")
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(f"/api/templates/{item.pk}/", {"body":"new"}, format="json")
        self.assertEqual(response.status_code, 200, response.data)
        item.refresh_from_db(); self.assertEqual(item.provider_status, ""); self.assertEqual(item.provider_id, "")

    def test_whatsapp_submit_sync_and_revision(self):
        template = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="logout"), channel="whatsapp", name="Welcome", body="Hello {{1}}", variable_mapping={"1":"name"}, whatsapp_examples={"1":"Sam"})
        self.client.force_authenticate(user=self.admin)
        with patch.dict("os.environ", {"WHATSAPP_ACCESS_TOKEN":"token", "WHATSAPP_BUSINESS_ACCOUNT_ID":"account", "WHATSAPP_GRAPH_API_VERSION":"v27.0"}), patch("notifications.services.requests.request") as req:
            req.return_value.ok = True; req.return_value.status_code = 200
            req.return_value.json.return_value = {"id":"meta-123", "status":"PENDING"}
            response = self.client.post(f"/api/templates/{template.pk}/submit/", {}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            template.refresh_from_db()
            self.assertEqual(template.revisions.count(), 1)
            self.assertEqual(self.client.post(f"/api/templates/{template.pk}/submit/", {}, format="json").status_code, 503)
            req.return_value.json.return_value = {"id":"meta-123", "name":template.provider_name, "language":template.language, "status":"APPROVED"}
            response = self.client.post(f"/api/templates/{template.pk}/sync/", {}, format="json")
            self.assertEqual(response.status_code, 200, response.data)
            template.refresh_from_db(); self.assertEqual(template.provider_status, "APPROVED")
            self.assertEqual(template.revisions.first().status, "APPROVED")

    def test_submission_timeout_does_not_blindly_resubmit(self):
        import requests
        template = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="logout"), channel="whatsapp", name="Welcome", body="Hello")
        self.client.force_authenticate(user=self.admin)
        with patch.dict("os.environ", {"WHATSAPP_ACCESS_TOKEN":"token", "WHATSAPP_BUSINESS_ACCOUNT_ID":"account", "WHATSAPP_GRAPH_API_VERSION":"v27.0"}), patch("notifications.services.requests.request", side_effect=requests.Timeout("secret")) as req:
            self.assertEqual(self.client.post(f"/api/templates/{template.pk}/submit/", {}, format="json").status_code, 503)
            self.assertEqual(self.client.post(f"/api/templates/{template.pk}/submit/", {}, format="json").status_code, 503)
            self.assertEqual(req.call_count, 1)
        template.refresh_from_db(); self.assertEqual(template.provider_status, "SUBMISSION_UNKNOWN")
        self.assertEqual(template.revisions.count(), 1)

    def test_verified_browser_registration_requires_provider_ownership(self):
        import uuid
        profile = UserProfile.objects.create(user=self.user)
        subscription = str(uuid.uuid4())
        self.client.force_authenticate(user=self.user)
        with patch.dict("os.environ", {"ONESIGNAL_IDENTITY_VERIFICATION_ENABLED":"true", "ONESIGNAL_APP_ID":"app", "ONESIGNAL_REST_API_KEY":"key"}), patch("notifications.views.request_json") as call:
            call.return_value = {"identity":{"external_id":str(profile.external_id)}, "subscriptions":[{"id":subscription, "type":"ChromePush", "enabled":True}]}
            self.assertEqual(self.client.post("/api/subscriptions/", {"subscription_id":subscription}, format="json").status_code, 201)
            call.return_value["identity"]["external_id"] = "someone-else"
            self.assertEqual(self.client.post("/api/subscriptions/", {"subscription_id":str(uuid.uuid4())}, format="json").status_code, 400)

    def test_schema_and_health_are_accessible(self):
        health = self.client.get("/api/health/")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.json(), {"status": "ok"})
        ready = self.client.get("/api/ready/")
        self.assertEqual(ready.status_code, 200)
        self.assertEqual(ready.json(), {"status": "ok", "database": "ok"})
        self.assertEqual(self.client.get("/api/schema/").status_code, 200)

    def test_database_enforces_case_insensitive_email(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            get_user_model().objects.create_user(username="another", email="USER@example.com", password="Good-Password-123!")

    def test_disabled_template_and_idempotent_dispatch(self):
        from .services import create_event, dispatch_event
        trigger = Trigger.objects.get(slug="login")
        template = NotificationTemplate.objects.create(trigger=trigger, channel="email", title="Hi", body="Body", enabled=False)
        event = create_event(self.user, "login")
        dispatch_event(event); dispatch_event(event)
        logs = NotificationLog.objects.filter(event=event, template=template)
        self.assertEqual(logs.count(), 1)
        self.assertEqual(logs.first().status, "skipped")
        self.assertEqual(logs.first().attempt_count, 0)

    def test_mock_mode_is_labeled_and_forbidden_without_debug(self):
        from django.test import override_settings
        from .services import deliver
        template = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="email", title="Hi", body="Body")
        with patch.dict("os.environ", {"NOTIFICATION_PROVIDER_MODE":"mock"}), override_settings(DEBUG=True), patch("notifications.services.requests.request") as call:
            result = deliver(template, self.user)
            self.assertEqual(result.status, "mocked"); self.assertIn("MOCK", result.error); call.assert_not_called()
        with patch.dict("os.environ", {"NOTIFICATION_PROVIDER_MODE":"mock"}), override_settings(DEBUG=False):
            self.assertEqual(deliver(template, self.user).status, "failed")

    def test_whatsapp_only_approved_allowed_sandbox_recipient_sent(self):
        from .services import deliver
        profile, _ = UserProfile.objects.get_or_create(user=self.user)
        profile.phone_number = "+15551234567"; profile.save()
        t = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="whatsapp", body="Hi {{1}}", variable_mapping={"1":"name"}, provider_name="notifyhub_test", provider_id="10", provider_status="PENDING")
        with patch.dict("os.environ", {"WHATSAPP_ACCESS_TOKEN":"token", "PHONE_NUMBER_ID":"123", "WHATSAPP_TEST_RECIPIENTS":"+15551234567", "WHATSAPP_GRAPH_API_VERSION":"v27.0"}), patch("notifications.services.requests.request") as call:
            call.return_value.ok=True; call.return_value.status_code=200; call.return_value.json.return_value={"messages":[{"id":"wamid.1"}]}
            self.assertEqual(deliver(t,self.user).status,"skipped"); call.assert_not_called()
            t.provider_status="APPROVED"; t.save()
            result=deliver(t,self.user); self.assertEqual(result.status,"accepted")
            self.assertEqual(call.call_args.kwargs["json"]["template"]["components"][0]["parameters"][0]["text"],"user@example.com")
            profile.phone_number="+15550000000"; profile.save()
            self.assertEqual(deliver(t,self.user).status,"skipped")
            self.assertEqual(call.call_count,1)

    def test_onesignal_send_targets_only_owned_web_subscriptions(self):
        import uuid
        from .services import deliver
        profile = UserProfile.objects.create(user=self.user)
        sub = str(uuid.uuid4()); PushSubscription.objects.create(user=self.user, subscription_id=sub)
        t=NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"),channel="web_push",title="Hi {{name}}",body="Welcome",variable_mapping={"name":"name"},destination_url="https://example.com/home")
        with patch.dict("os.environ", {"ONESIGNAL_APP_ID":"app", "ONESIGNAL_REST_API_KEY":"key", "ONESIGNAL_IDENTITY_VERIFICATION_ENABLED":"true"}), patch("notifications.services.requests.request") as call:
            call.return_value.ok=True; call.return_value.status_code=200
            call.return_value.json.side_effect=[{"identity":{"external_id":str(profile.external_id)},"subscriptions":[{"id":sub,"type":"ChromePush","enabled":True},{"id":"other","type":"AndroidPush"}]},{"id":"notification-id"}]
            self.assertEqual(deliver(t,self.user).status,"accepted")
            data=call.call_args.kwargs["json"]
            self.assertEqual(data["include_subscription_ids"],[sub]); self.assertFalse(data["isAndroid"]); self.assertEqual(data["url"],"https://example.com/home")

    def test_onesignal_missing_message_id_is_unknown(self):
        import uuid
        from .services import deliver
        profile = UserProfile.objects.create(user=self.user)
        subscription = str(uuid.uuid4())
        PushSubscription.objects.create(user=self.user, subscription_id=subscription)
        template = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"),channel="web_push",title="Hi",body="Hello")
        settings = {"ONESIGNAL_APP_ID":"app", "ONESIGNAL_REST_API_KEY":"key", "ONESIGNAL_IDENTITY_VERIFICATION_ENABLED":"true", "NOTIFICATION_PROVIDER_MODE":"real"}
        with patch.dict("os.environ",settings), patch("notifications.services.requests.request") as call:
            call.return_value.ok=True; call.return_value.status_code=200
            call.return_value.json.side_effect=[{"identity":{"external_id":str(profile.external_id)},"subscriptions":[{"id":subscription,"type":"ChromePush","enabled":True}]},{}]
            log=deliver(template,self.user)
        self.assertEqual(log.status,"unknown")
        self.assertEqual(log.attempt_count,1)

    def test_whatsapp_rejection_and_missing_credentials(self):
        t=NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"),channel="whatsapp",body="Hello",provider_id="123",provider_name="notifyhub_test",provider_status="PENDING")
        self.client.force_authenticate(user=self.admin)
        with patch.dict("os.environ", {"WHATSAPP_ACCESS_TOKEN":"token", "WHATSAPP_GRAPH_API_VERSION":"v27.0"}), patch("notifications.services.requests.request") as call:
            call.return_value.ok=True; call.return_value.status_code=200; call.return_value.json.return_value={"id":"123","name":"notifyhub_test","language":"en_US","status":"REJECTED","rejected_reason":"TAG_CONTENT_MISMATCH"}
            self.assertEqual(self.client.post(f"/api/templates/{t.pk}/sync/").status_code,200)
            t.refresh_from_db(); self.assertEqual(t.provider_rejection_reason,"TAG_CONTENT_MISMATCH")

    def test_partial_channel_failure_does_not_block_email_acceptance(self):
        import uuid
        trigger=Trigger.objects.get(slug="login")
        NotificationTemplate.objects.create(trigger=trigger, channel="email", enabled=True, title="Hi", body="Hello {{person}}", variable_mapping={"person":"name"})
        NotificationTemplate.objects.create(trigger=trigger, channel="web_push", enabled=True, title="Hi", body="Hello")
        UserProfile.objects.create(user=self.user)
        PushSubscription.objects.create(user=self.user, subscription_id=uuid.uuid4())
        with patch.dict("os.environ", {"BREVO_API_KEY":"key", "BREVO_FROM_EMAIL":"sender@example.com", "ONESIGNAL_APP_ID":"", "NOTIFICATION_PROVIDER_MODE":"real"}), patch("notifications.services.requests.request") as call:
            call.return_value.ok=True; call.return_value.status_code=201; call.return_value.json.return_value={"messageId":"brevo-id"}
            self.assertEqual(self.login().status_code,200)
        self.assertEqual(NotificationLog.objects.filter(event__trigger=trigger,status="accepted",channel="email").count(),1)
        self.assertEqual(NotificationLog.objects.filter(event__trigger=trigger,status="failed",channel="web_push").count(),1)

    def test_missing_provider_credentials_and_invalid_variables_fail(self):
        from .services import deliver
        template=NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="email", title="Hi", body="Hello")
        with patch.dict("os.environ", {"BREVO_API_KEY":"", "NOTIFICATION_PROVIDER_MODE":"real"}):
            self.assertEqual(deliver(template,self.user).status,"failed")
        template.body="Hello {{unknown}}"; template.save()
        from django.test import override_settings
        with patch.dict("os.environ", {"NOTIFICATION_PROVIDER_MODE":"mock"}), override_settings(DEBUG=True):
            self.assertEqual(deliver(template,self.user).status,"failed")

    def test_web_push_destination_must_be_https_without_credentials(self):
        self.client.force_authenticate(user=self.admin)
        trigger = Trigger.objects.get(slug="login")
        payload={"trigger":trigger.id, "channel":"web_push", "name":"push", "title":"Hi", "body":"Body", "destination_url":"http://example.com/path"}
        self.assertEqual(self.client.post("/api/templates/",payload,format="json").status_code,400)
        payload["destination_url"]="https://user:password@example.com/path"
        self.assertEqual(self.client.post("/api/templates/",payload,format="json").status_code,400)

    def test_template_save_rejects_unmapped_or_malformed_variables(self):
        self.client.force_authenticate(user=self.admin)
        trigger = Trigger.objects.get(slug="login")
        payload = {"trigger":trigger.id, "channel":"email", "title":"Hi", "body":"Hello {{missing}}", "variable_mapping":{}}
        self.assertEqual(self.client.post("/api/templates/", payload, format="json").status_code, 400)
        payload["body"] = "Hello {{bad name}}"
        self.assertEqual(self.client.post("/api/templates/", payload, format="json").status_code, 400)
        payload.update(channel="whatsapp", body="Hi {{name}}", variable_mapping={"name":"name"})
        self.assertEqual(self.client.post("/api/templates/", payload, format="json").status_code, 400)

    def test_expired_whatsapp_token_and_rate_limit_are_sanitized(self):
        from .services import deliver
        profile, _ = UserProfile.objects.get_or_create(user=self.user)
        profile.phone_number = "+15551234567"; profile.save()
        template = NotificationTemplate.objects.create(trigger=Trigger.objects.get(slug="login"), channel="whatsapp", body="Hello", provider_name="notifyhub_test", provider_status="APPROVED")
        settings = {"WHATSAPP_ACCESS_TOKEN":"sensitive-token", "PHONE_NUMBER_ID":"123", "WHATSAPP_TEST_RECIPIENTS":"+15551234567", "WHATSAPP_GRAPH_API_VERSION":"v27.0", "NOTIFICATION_PROVIDER_MODE":"real"}
        with patch.dict("os.environ", settings), patch("notifications.services.requests.request") as call:
            call.return_value.ok = False
            for code, expected in [(401,"credentials"), (429,"rate limit")]:
                call.return_value.status_code = code
                log = deliver(template,self.user)
                self.assertEqual(log.status,"failed")
                self.assertIn(expected,log.error)
                self.assertNotIn("sensitive-token",log.error)
            self.assertEqual(call.call_count,2)

    def test_updated_template_is_used_in_provider_payload(self):
        trigger = Trigger.objects.get(slug="login")
        template = NotificationTemplate.objects.create(trigger=trigger,channel="email",title="Welcome",body="Old",enabled=True)
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(f"/api/templates/{template.pk}/", {"body":"Updated {{person}}", "variable_mapping":{"person":"name"}}, format="json")
        self.assertEqual(response.status_code, 200)
        self.client.force_authenticate(user=None)
        with patch.dict("os.environ", {"BREVO_API_KEY":"test", "BREVO_FROM_EMAIL":"test@example.com", "NOTIFICATION_PROVIDER_MODE":"real"}), patch("notifications.services.requests.request") as call:
            call.return_value.ok=True; call.return_value.status_code=201; call.return_value.json.return_value={"messageId":"test-id"}
            self.assertEqual(self.login().status_code, 200)
            self.assertEqual(call.call_args.kwargs["json"]["textContent"], "Updated user@example.com")

    def test_login_logout_all_channels_and_toggle_with_mocked_providers(self):
        import uuid
        from unittest.mock import Mock
        profile = UserProfile.objects.create(user=self.user, phone_number="+15551234567")
        subscription = str(uuid.uuid4())
        PushSubscription.objects.create(user=self.user, subscription_id=subscription)
        templates = {}
        for slug in ("login", "logout"):
            trigger = Trigger.objects.get(slug=slug)
            for channel in ("whatsapp", "email", "web_push"):
                templates[(slug,channel)] = NotificationTemplate.objects.create(
                    trigger=trigger, channel=channel, title="" if channel=="whatsapp" else f"{slug} title",
                    body=f"{slug} body", enabled=True, provider_name="notifyhub_test" if channel=="whatsapp" else "",
                    provider_status="APPROVED" if channel=="whatsapp" else "")
        settings = {"NOTIFICATION_PROVIDER_MODE":"real", "BREVO_API_KEY":"test", "BREVO_FROM_EMAIL":"sender@example.com",
                    "WHATSAPP_ACCESS_TOKEN":"test", "PHONE_NUMBER_ID":"123", "WHATSAPP_TEST_RECIPIENTS":"+15551234567",
                    "WHATSAPP_GRAPH_API_VERSION":"v27.0", "ONESIGNAL_APP_ID":"test", "ONESIGNAL_REST_API_KEY":"test",
                    "ONESIGNAL_IDENTITY_VERIFICATION_ENABLED":"true"}
        requests_seen = []
        def provider(method, url, **kwargs):
            requests_seen.append((method,url,kwargs.get("json")))
            if "/users/by/external_id/" in url:
                data={"identity":{"external_id":str(profile.external_id)},"subscriptions":[{"id":subscription,"type":"ChromePush","enabled":True}]}
            elif "brevo.com" in url: data={"messageId":"mock-brevo"}
            elif url.endswith("/messages"): data={"messages":[{"id":"mock-whatsapp"}]}
            else: data={"id":"mock-onesignal"}
            return Mock(ok=True,status_code=200,json=Mock(return_value=data))
        with patch.dict("os.environ",settings), patch("notifications.services.requests.request",side_effect=provider):
            tokens = self.login().data
            event = NotificationEvent.objects.filter(user=self.user,trigger__slug="login").latest("created_at")
            self.assertEqual(list(event.logs.order_by("channel").values_list("status",flat=True)),["accepted"]*3)
            self.client.credentials(HTTP_AUTHORIZATION="Bearer "+tokens["access"])
            self.assertEqual(self.client.post("/api/auth/logout/",{"refresh":tokens["refresh"]},format="json").status_code,204)
            event = NotificationEvent.objects.filter(user=self.user,trigger__slug="logout").latest("created_at")
            self.assertEqual(list(event.logs.order_by("channel").values_list("status",flat=True)),["accepted"]*3)
            self.client.credentials()
            templates[("login","email")].enabled=False; templates[("login","email")].save()
            self.assertEqual(self.login().status_code,200)
            event = NotificationEvent.objects.filter(user=self.user,trigger__slug="login").latest("created_at")
            self.assertEqual(dict(event.logs.values_list("channel","status")),{"email":"skipped","whatsapp":"accepted","web_push":"accepted"})
            templates[("login","email")].enabled=True; templates[("login","email")].save()
            self.assertEqual(self.login().status_code,200)
            event = NotificationEvent.objects.filter(user=self.user,trigger__slug="login").latest("created_at")
            self.assertEqual(event.logs.get(channel="email").status,"accepted")
        email_bodies=[payload["textContent"] for _,url,payload in requests_seen if "brevo.com" in url]
        self.assertIn("login body",email_bodies)
        self.assertIn("logout body",email_bodies)
