# Proposed data and API design

## Data
- User: Django user, unique email, staff flag and optional verified phone number.
- Trigger: unique slug, label, description, enabled; registering a slug does not wire an event source.
- NotificationTemplate: trigger, channel (whatsapp/email/web_push), enabled, title/subject, body, variable mapping JSON, provider template name/language/status/id; unique (trigger, channel).
- PushSubscription: user, OneSignal subscription ID, active, timestamps; ownership verified via OneSignal identity integration.
- DeliveryAttempt: user, trigger, template, channel, status, provider identifier, sanitized error and UTC timestamps. API acceptance is distinct from confirmed delivery.

## Proposed endpoints
- POST /api/auth/register/, /login/, /refresh/, /logout/; GET /api/auth/me/.
- Admin: /api/triggers/ and /api/templates/ CRUD; POST /api/templates/{id}/test/, /submit/, /sync/.
- Admin: GET /api/deliveries/.
- User: POST /api/push/identity/; subscription lifecycle through OneSignal SDK.
- GET /api/schema/, /api/docs/ and /api/health/.

Details may change as provider contracts and security requirements are verified.
