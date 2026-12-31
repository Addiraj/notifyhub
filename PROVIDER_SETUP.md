# Provider setup and verification

These integrations have automated mocked HTTP tests; no live provider delivery or approval has been verified. Never commit credentials. The backend loads `backend/.env` when present; process environment variables take precedence. `.env.example` is a reference. Apply migrations first. The frontend API and OneSignal setup require HTTPS in deployment; set `CORS_ALLOWED_ORIGINS` to the exact Vercel origin.

Test sends are limited to the signed-in administrator by default. To authorize additional registered accounts, set `NOTIFYHUB_TEST_RECIPIENT_USER_IDS` to their comma-separated numeric user IDs on the backend; remove IDs when no longer needed. The WhatsApp sandbox recipient allowlist still applies. Sensitive endpoints have per-process application throttles; use a shared atomic rate limiter at the trusted edge for multi-worker or production deployments.

## WhatsApp Cloud API test account

1. In Meta for Developers, create an app with the WhatsApp product and use its Cloud API test phone number and test WhatsApp Business Account. Add each recipient to Meta's test-recipient list and complete Meta's verification steps.
2. Set `WHATSAPP_ACCESS_TOKEN` to the test access token, `PHONE_NUMBER_ID` to the test sender ID, `WHATSAPP_BUSINESS_ACCOUNT_ID` to its WABA ID, and `WHATSAPP_GRAPH_API_VERSION` to a supported version, for example `v27.0` as shown in the current Meta reference. Test tokens expire; replace them as needed. Set `WHATSAPP_TEST_RECIPIENTS` to a comma-separated list of allowed E.164 test phone numbers, such as `+15551234567`. NotifyHub checks this extra allowlist, but operators must also ensure the sender is Meta's sandbox number; this cannot be inferred from an ID locally.
3. In Notification Settings, create a WhatsApp template with a body such as `Hello {{1}}, your login completed.`, mapping `{"1":"name"}`, and examples `{"1":"Sam"}`. Choose UTILITY or MARKETING, the language and a name. The body-only integration uses generated provider names containing lowercase letters, digits and underscores, sequential numeric parameters, a 1024-character limit and nonempty examples. Meta can impose additional review and content rules.
4. Save, then submit. Meta assigns the provider ID and actual status. Sync manually until Meta reports its state; any `rejected_reason` returned by Meta appears in the API and settings table. The code sends only when status is `APPROVED`. Changing a submitted body, language, mapping, examples or category clears the current association and allows a new provider revision; old revision records remain.
5. Test-send to a user whose profile phone is on both allowlists. A timeout during submission is an unknown outcome: use Sync to search by the recorded provider name; do not blindly submit again. `accepted` on a send is not proof the device received it. Expired token, permission, recipient and rate-limit responses appear as sanitized errors. There is no automatic retry.

Meta references: [WABA templates](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates/), [template fields and rejection reason](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-hsm/), and [Cloud API overview](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview).

## Brevo transactional email

1. Create a Brevo account, obtain a transactional API key, and verify an authorized sender/domain in Brevo. Set `BREVO_API_KEY`, `BREVO_FROM_EMAIL`, and `BREVO_FROM_NAME` on the backend.
2. In Notification Settings create an Email template with subject and body, for example `Hello {{person}}` and mapping `{"person":"name"}`. Template content is stored locally and sent as `textContent` via Brevo's transactional email API; no Brevo template needs to be created. Text is not interpreted as HTML, so user variables cannot inject HTML. HTML email rendering is not implemented.
3. Save, enable and test-send to the signed-in admin's account email. The `messageId` is stored when Brevo accepts the request. Check the actual inbox and Brevo activity separately.

Reference: [Brevo transactional email API](https://developers.brevo.com/reference/send-transac-email).

## OneSignal Web Push

1. Create a OneSignal app for **Web Push**, configured for the exact HTTPS Vercel origin. Deploy `frontend/public/OneSignalSDKWorker.js` at `/OneSignalSDKWorker.js` on that origin; verify the URL returns the JavaScript file, not the SPA fallback. If another root-scoped worker already exists, plan a worker migration before deployment.
2. Set `ONESIGNAL_APP_ID`, `ONESIGNAL_REST_API_KEY`, and `ONESIGNAL_IDENTITY_PRIVATE_KEY` on the backend. Generate an Identity Verification key pair in OneSignal and preserve PEM newlines (or literal `\n`). Enable token Identity Verification in OneSignal, then set `ONESIGNAL_IDENTITY_VERIFICATION_ENABLED=true`. The frontend obtains a short-lived identity token from the authenticated backend; the private key never goes to the browser.
3. Set frontend `VITE_API_BASE_URL` to the deployed backend `/api` URL, and backend `CORS_ALLOWED_ORIGINS` to the exact frontend origin. Build/redeploy. For local testing, configure the matching localhost origin in OneSignal and its localhost option.
4. Sign in, click **Subscribe to browser notifications**, and accept the browser permission. The SDK links the browser to the authenticated external ID, and the backend checks ownership against OneSignal before storing the subscription. Use **Unsubscribe** to opt out. Sign out before changing accounts; the SDK logout unlinks the current browser identity. Permission denial must be changed in the browser's site settings. If ID ownership or provider state has not propagated, retry registration after the SDK settles.
5. Create a Web Push template with title and body. An optional destination URL must be HTTPS. Enable it and test-send to the signed-in admin. Only locally active IDs that still belong to that user's verified OneSignal identity and are web push types are targeted. Check the browser and OneSignal activity: an accepted notification ID is not proof of display.

References: [Web SDK](https://documentation.onesignal.com/docs/en/web-sdk-reference), [service worker](https://documentation.onesignal.com/docs/en/onesignal-service-worker), [identity verification](https://documentation.onesignal.com/docs/en/identity-verification), [send message](https://documentation.onesignal.com/reference/create-message).

## Modes and execution

`NOTIFICATION_PROVIDER_MODE=real` is the default. Missing credentials fail clearly. Set `NOTIFICATION_PROVIDER_MODE=mock` only with `NOTIFYHUB_DEBUG=true` for local development/tests; mock logs are labeled `mocked`, contain no provider identifier, and never call a provider. WhatsApp submission and approval sync are unavailable in mock mode; approval is never simulated.

Dispatch runs synchronously after authentication. Each event/template has at most one recorded automatic attempt. Disabled templates, missing recipients and unapproved WhatsApp templates are recorded as `skipped`; accepted, failed, unknown and mock outcomes are distinct. Requests use bounded connect/read timeouts; ambiguous outcomes are `unknown` and are not automatically retried. With three channels a login/logout may wait for multiple sequential network timeouts. A process crash can leave a pending attempt; there is no worker or automatic replay, so review the log before taking manual action. Real provider credentials and a deployed origin are required to verify the full workflow.
