# NotifyHub

NotifyHub is a Django REST Framework and React application for configuring and auditing login/logout notifications across WhatsApp, transactional email, and browser Web Push. Provider responses are recorded as accepted, failed, skipped, or unknown; acceptance is not proof of end-user delivery.

**Deployment state:** Deployed and live on **Render** (Django + PostgreSQL) and **Vercel** (React + Vite) with GitHub Actions CI passing. Cross-origin API communication, hosted admin login, `ONESIGNAL_IDENTITY_VERIFICATION_ENABLED=true`, and live **Email** and **Web Push** notifications for both **Login** and **Logout** are verified. Both **WhatsApp** templates are submitted with a permanent Meta System User token and are currently **`PENDING` Meta approval** (real WhatsApp delivery pending approval). The walkthrough video link is included below.

| Resource | URL |
| --- | --- |
| GitHub repository | https://github.com/Addiraj/notifyhub |
| GitHub Actions CI | https://github.com/Addiraj/notifyhub/actions/runs/52950737714 (passed) |
| Frontend (Vercel) | https://notifyhub-seven-iota.vercel.app |
| Backend API (Render) | https://notifyhub-api-q32n.onrender.com |
| API docs (Swagger UI) | https://notifyhub-api-q32n.onrender.com/api/docs/ |
| OpenAPI schema | https://notifyhub-api-q32n.onrender.com/api/schema/ |
| Walkthrough video | https://drive.google.com/drive/folders/1PG_LSKXO6xonqhf92FJIkFXB8c-2456k |

## Features

- Email/password registration, JWT login, refresh rotation, and refresh-token logout invalidation.
- Successful Login and Logout events with independent channel dispatch.
- Administrator-only trigger/template configuration, test sends, WhatsApp approval sync, provider status, and activity logs.
- Brevo transactional email with locally stored templates and escaped variable rendering.
- Meta WhatsApp Cloud API template submission, approval sync, and approved-template sends. Pending templates are skipped.
- OneSignal Web Push identity verification, browser subscription association, and notifications to the intended user's active subscriptions.
- Paginated activity logs, filterable API collections, OpenAPI schema, Swagger UI, an anonymous process health endpoint, and a database readiness endpoint.

## Assignment mapping

| Assignment area | NotifyHub implementation |
| --- | --- |
| Authentication and roles | Django password hashing, JWT access/refresh, staff-only administration, profile endpoint |
| Notification data model | Trigger, NotificationTemplate, PushSubscription, NotificationEvent, NotificationLog plus database constraints/indexes |
| Provider integrations | Separate WhatsApp, Brevo, and OneSignal adapters behind a common dispatcher |
| Configuration and tests | Admin API/UI, provider status, test-send, mocks for tests/development, provider outcome logs |
| Documentation and delivery | This README, [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md), [PROVIDER_SETUP.md](PROVIDER_SETUP.md), CI workflow, tests, requirements checklist |

The precise checklist is in [REQUIREMENTS_CHECKLIST.md](REQUIREMENTS_CHECKLIST.md). The assignment PDF remains the authority for assessment scope.

## Architecture

```mermaid
flowchart LR
  Browser[React + Vite on Vercel] -->|HTTPS + JWT| API[Django REST API on Render]
  Browser -->|OneSignal Web SDK| OS[OneSignal]
  API --> DB[(PostgreSQL)]
  API -->|template review and approved sends| Meta[Meta WhatsApp Cloud API]
  API -->|transactional email| Brevo[Brevo API]
  API -->|targeted browser push| OS
  API --> Logs[Notification events and delivery logs]
```

Notification delivery currently runs synchronously in the request. Per-provider HTTP calls have bounded connect/read timeouts; channel failures are isolated and ambiguous sends are not blindly retried. This keeps the assessment deployment simple, but login/logout can wait on provider responses. Use an always-on Render web service for a user-facing deployment; free services can cold start beyond the frontend's 45-second request timeout.

## Technology

- Backend: Python 3.12, Django 5.2, Django REST Framework, SimpleJWT, PostgreSQL, Gunicorn, WhiteNoise.
- Frontend: React 18, TypeScript, Vite, Tailwind CSS, Axios, OneSignal Web SDK.
- Hosting target: Render for Django/PostgreSQL; Vercel for the static SPA.
- CI: GitHub Actions, PostgreSQL service, Python tests, frontend lint/typecheck/tests/build.

## Database design

```mermaid
erDiagram
  AUTH_USER ||--o{ PUSH_SUBSCRIPTION : owns
  AUTH_USER ||--o{ NOTIFICATION_EVENT : causes
  TRIGGER ||--o{ NOTIFICATION_TEMPLATE : configures
  TRIGGER ||--o{ NOTIFICATION_EVENT : identifies
  NOTIFICATION_EVENT ||--o{ NOTIFICATION_LOG : records
  NOTIFICATION_TEMPLATE ||--o{ NOTIFICATION_LOG : uses
  AUTH_USER ||--o{ NOTIFICATION_LOG : receives
  AUTH_USER ||--|| USER_PROFILE : extends
```

`NotificationTemplate` has a database-enforced unique `(trigger, channel)` constraint: one logical template per channel. WhatsApp provider revisions are represented by the provider identifier/status on that logical template; editing approval-relevant content clears the current provider submission state before the new revision is submitted. Events and channel logs are durable database records. See `backend/notifications/models.py` and migrations for exact fields and constraints.

## API endpoints

| Method | Path | Access / purpose |
| --- | --- | --- |
| POST | `/api/auth/register/` | Public account registration |
| POST | `/api/auth/login/` | Public login; records Login event after success |
| POST | `/api/auth/refresh/` | Refresh rotating JWT |
| POST | `/api/auth/logout/` | Authenticated logout; invalidates refresh and records one Logout event |
| GET | `/api/auth/me/` | Current user's profile |
| GET/POST/PATCH/DELETE | `/api/triggers/` | Staff-only trigger management |
| GET/POST/PATCH/DELETE | `/api/templates/` | Staff-only template management |
| POST | `/api/templates/{id}/test-send/` | Staff-only, recipient-restricted test delivery |
| POST | `/api/templates/{id}/submit/` | Staff-only Meta WhatsApp template submission |
| POST | `/api/templates/{id}/sync/` | Staff-only WhatsApp approval synchronization |
| GET/POST/DELETE | `/api/subscriptions/` | Current user's browser subscriptions only |
| GET | `/api/logs/` | Staff-only, paginated notification activity |
| GET | `/api/provider-status/` | Staff-only configuration status; never returns secrets |
| GET | `/api/health/` | Public process health check |
| GET | `/api/ready/` | Public readiness check including database connectivity; used by Render's health check |
| GET | `/api/schema/` | OpenAPI schema |
| GET | `/api/docs/` | Swagger UI |

Collection endpoints use page-number pagination. Filters supported by the activity view are documented in OpenAPI. Provider test endpoints do not allow arbitrary send payloads or arbitrary recipient numbers; WhatsApp sandbox allowlisting is also enforced.

## Local installation

Prerequisites: Python 3.12, Node.js 24, and PostgreSQL (or SQLite for local-only development).

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
python backend\manage.py migrate
python backend\manage.py seed_notifications
python backend\manage.py runserver
```

In a second terminal:

```powershell
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

For local SQLite, keep `NOTIFYHUB_DEBUG=true`. To use local PostgreSQL, provide either `DATABASE_URL` or the `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT` fields in `backend/.env`. Production requires PostgreSQL via `DATABASE_URL`. Never commit either `.env` file.

## Environment variables

### Backend

| Variable | Required | Purpose |
| --- | --- | --- |
| `NOTIFYHUB_ENV` | Production | Set to `production` on Render. |
| `NOTIFYHUB_DEBUG` | Production | Must be `false` in production. |
| `SECRET_KEY` | Yes | Django signing secret; generate a unique value in Render. |
| `ALLOWED_HOSTS` | Yes | Exact API hostnames, comma-separated. Render's `RENDER_EXTERNAL_HOSTNAME` is also accepted. |
| `DATABASE_URL` | Production | PostgreSQL URL; Render Blueprint wires the internal connection string. |
| `CORS_ALLOWED_ORIGINS` | Production | Exact HTTPS Vercel origin(s), no wildcard. |
| `CSRF_TRUSTED_ORIGINS` | If using session/admin across origins | Exact trusted HTTPS origins. |
| `TRUST_PROXY_SSL_HEADER` | Render | `true` for Render's TLS-terminating trusted proxy. |
| `NOTIFICATION_PROVIDER_MODE` | Yes | `real` for deployment. `mock` is for explicitly enabled development/tests only. |
| `WHATSAPP_ACCESS_TOKEN` | WhatsApp | Server-side Meta access token. |
| `PHONE_NUMBER_ID` | WhatsApp | Meta sender phone-number ID. |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | WhatsApp | WhatsApp Business Account ID. |
| `WHATSAPP_GRAPH_API_VERSION` | WhatsApp | Graph API version, currently configured in example as `v27.0`. |
| `WHATSAPP_TEST_RECIPIENTS` | WhatsApp tests | Comma-separated E.164 sandbox-recipient allowlist. |
| `BREVO_API_KEY` | Email | Server-side Brevo API key. |
| `BREVO_FROM_EMAIL` | Email | Verified Brevo sender. |
| `BREVO_FROM_NAME` | Email | Sender display name. |
| `ONESIGNAL_APP_ID` | Web Push | OneSignal app ID. |
| `ONESIGNAL_REST_API_KEY` | Web Push | Server-side OneSignal REST API key. |
| `ONESIGNAL_IDENTITY_VERIFICATION_ENABLED` | Web Push | Set `true` after enabling identity verification and providing its key. |
| `ONESIGNAL_IDENTITY_PRIVATE_KEY` | Web Push | Server-side ES256 identity-verification key. |
| `NOTIFYHUB_TEST_RECIPIENT_USER_IDS` | Optional | Additional registered user IDs permitted for admin test-send; default is the signed-in admin. |

Frontend variables are build-time public values only:

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE_URL` | Deployed API base ending in `/api`, for example `https://notifyhub-api.onrender.com/api`. |
| `VITE_ONESIGNAL_APP_ID` | Public OneSignal app ID matching the backend app. Never put a REST key here. |

Examples are in `backend/.env.example` and `frontend/.env.example`. The complete provider setup is in [PROVIDER_SETUP.md](PROVIDER_SETUP.md).

## Administrator setup

There is no hardcoded or pre-created administrator. After the production database has migrated, open the Render service Shell and run:

```sh
python manage.py createsuperuser
```

Enter the administrator's email/username and a unique password interactively. Do not place the password in the repository or a build command. Sign in at the deployed frontend using that account. The application checks Django's `is_staff` flag for administrator-only APIs.

## Supported triggers and template workflow

Only `login` and `logout` have implemented event sources. `seed_notifications` creates those trigger definitions idempotently. Creating another trigger does not make it dispatch; its application event source must be implemented first.

In the administrator's **Notification Settings** page:

1. Create one template per desired trigger/channel and map every variable.
2. Save the template; use Edit to revise it and Enable/Disable to control dispatch.
3. WhatsApp templates must be submitted to Meta and synchronized until Meta reports `APPROVED`. Pending/rejected templates are not sent. A status sync reads Meta's actual response; it never manufactures approval.
4. Use Test send to send to the current admin or an explicitly allowlisted test user. Inspect the resulting status and Notification Activity.
5. A `provider accepted` result means the API accepted the request, not that a device received it. `unknown` means the provider outcome is ambiguous; inspect provider activity before any manual retry.

## Browser Web Push

On the final HTTPS frontend origin, configure the OneSignal app's Web Push site/origin and deploy `frontend/public/OneSignalSDKWorker.js` at `/OneSignalSDKWorker.js`. Configure the same public app ID at Vercel and the REST key plus identity-verification private key at Render. Enable identity verification in OneSignal and set `ONESIGNAL_IDENTITY_VERIFICATION_ENABLED=true`. Then sign in, choose **My Profile → Enable notifications**, and allow the browser prompt. Test on a second subscribed browser for Login notifications because Login dispatch happens before the new browser can associate itself with the session. Logout dispatch happens before the current browser signs out. See provider and lifecycle limitations in `PROVIDER_SETUP.md`.

## Tests and checks

```powershell
python backend\manage.py test notifications
python backend\manage.py check
python backend\manage.py makemigrations --check --dry-run
cd frontend
npm ci
npm run lint
npm run typecheck
npm run test
npm run build
```

GitHub Actions runs Django tests against PostgreSQL and frontend lint, typecheck, tests, build, and service-worker output checks on pushes and pull requests. Mocked provider responses validate failure paths; they do not prove live delivery.

## Deployment

1. Push the repository to GitHub. Confirm `.env` files, `.venv`, `node_modules`, local SQLite, caches, and build output are excluded.
2. In Render, create a Blueprint from `render.yaml`. Review the plan and database retention/cost before approving. Enter only provider secrets in Render's environment screen; this Blueprint uses `sync: false` for secrets and the two frontend-origin settings.
3. Set `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` to the final Vercel HTTPS origin (`https://notifyhub-seven-iota.vercel.app`). On Render's Free tier (`render.yaml`), `startCommand` runs migrations and the idempotent trigger seed automatically. Create the administrator interactively via Render PostgreSQL's External Database URL (see [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md)).
4. In Vercel, import this repository with **Root Directory** `frontend`, framework Vite, build command `npm run build`, output directory `dist`, and install command `npm ci`. Set `VITE_API_BASE_URL` to the Render API's `/api` URL and `VITE_ONESIGNAL_APP_ID` to the public OneSignal app ID.
5. Set up the OneSignal web origin/service worker and verify CORS/API behavior using the deployed HTTPS origins. Only then update the placeholder URLs above and record a walkthrough.

Detailed exact dashboard steps and release verification are in [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md). A Render free web service sleeps after inactivity and can take about a minute to wake; the app's Axios timeout is 45 seconds. The Render free PostgreSQL plan also expires after 30 days. Free plans are suitable for a temporary assessment preview, not a reliable public production service. Choose an always-on web service and persistent database for a live production site.

## Security and limitations

- Provider secrets are backend-only. `VITE_*` values are public build-time variables.
- Production requires `DEBUG=false`, explicit hosts, HTTPS CORS origins, secure cookies, HSTS, PostgreSQL, and HTTPS redirect/proxy configuration.
- Application throttles use the default process-local cache. Configure a trusted shared atomic rate limiter before multi-worker or high-risk public use.
- Delivery is synchronous; a process crash can strand a pending attempt. There is no durable background worker, provider delivery receipt webhook, or automatic retry for ambiguous results.
- WhatsApp templates for Login and Logout are submitted and currently `PENDING` Meta approval. A pending template is safely skipped and cannot be treated as working until Meta approves it and real delivery is verified.
- Logout invalidates the submitted refresh token; an already issued access token remains valid until its short expiry. The app is not a penetration-tested or independently certified service.
- The backend, frontend, repository, CI, and walkthrough video folder links above are live. Note that WhatsApp delivery remains pending Meta approval.

See [SECURITY_REVIEW.md](SECURITY_REVIEW.md), [TEST_REPORT.md](TEST_REPORT.md), and [PROGRESS.md](PROGRESS.md) for findings and current evidence.
