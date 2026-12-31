# NotifyHub deployment guide

Target topology: Django REST API and PostgreSQL on Render; React + Vite static frontend on Vercel.

**Current status (31 December 2026):**
- **GitHub:** Pushed to `https://github.com/Addiraj/notifyhub` (`main`, public). CI workflow passed both `frontend` and `backend` jobs (run `52950737714`).
- **Render:** Deployed and verified at **`https://notifyhub-api-q32n.onrender.com`** (Free tier `notifyhub-api` + `notifyhub-postgres`). Verified `/api/health/` (`{"status":"ok"}`), `/api/ready/` (`{"status":"ok","database":"ok"}`), `/api/schema/` (OpenAPI 3.0.3, 27,709 bytes), `/api/docs/`, 401 auth guards on admin endpoints, and CORS allowing `https://notifyhub-seven-iota.vercel.app` while blocking untrusted origins.
- **Vercel:** Deployed at **`https://notifyhub-seven-iota.vercel.app`** (team `SimpleON`, project `notifyhub`, Root Directory `frontend`). `VITE_API_BASE_URL=https://notifyhub-api-q32n.onrender.com/api` is configured for Production and Preview. Deep links (`/login`, `/dashboard`, `/admin/settings`) return HTTP 200 HTML, and `/OneSignalSDKWorker.js` returns HTTP 200 `application/javascript; charset=utf-8` with `Service-Worker-Allowed: /`.
- **Remaining:** Create the administrator account via Render's External Database URL (`createsuperuser`), verify hosted login/logout, database persistence across refreshes, provider status, OneSignal Web Push on the Vercel origin, and real provider deliveries; record the walkthrough video.

## Before provisioning

1. Review [SECURITY_REVIEW.md](SECURITY_REVIEW.md). The default DRF throttle cache is process-local, so add a trusted shared atomic edge/API rate limiter before public production traffic. Provider delivery is synchronous and has no durable queue or delivery receipt webhook.
2. Choose paid/always-on Render web compute and a durable PostgreSQL plan for a public production service. Render Free web services sleep after 15 minutes and may take about a minute to start; Free PostgreSQL expires after 30 days. This app's frontend request timeout is 45 seconds. A free service/database can be used for a short-lived assessment preview only, with that limitation stated.
3. Ensure provider accounts are ready. Meta Login remains pending in the current evidence; WhatsApp sends will be skipped until approval. The Logout WhatsApp template has not yet been configured. Do not disable backend provider checks or claim delivery while Meta review is pending.
4. Make sure no `.env` values are in source control. Never send backend provider secrets through Vercel or put them in `VITE_*` variables.

## GitHub source repository

Already created and pushed to **`https://github.com/Addiraj/notifyhub`** (`main`, public). GitHub Actions CI (`.github/workflows/ci.yml`) runs automatically on push and pull request; run `52950737714` passed both `frontend` and `backend` jobs (PostgreSQL 16 service + `manage.py check --deploy`).

If you push updates from this Windows workspace and encounter a Git dubious-ownership warning, prefix Git commands with `-c safe.directory=F:/Notifyhub` (or configure `safe.directory` locally). Never stage `backend/.env`, `backend/.env.dev-admin`, `frontend/.env`, `.venv/`, `node_modules/`, `backend/db.sqlite3`, caches, or build output.

## Vercel frontend

Project **`notifyhub`** (team `SimpleON`) is already linked to `Addiraj/notifyhub` with **Root Directory** `frontend` and deployed to **`https://notifyhub-seven-iota.vercel.app`**.

**Environment variables configured on Vercel (`notifyhub`, team `SimpleON`):**
- `VITE_API_BASE_URL=https://notifyhub-api-q32n.onrender.com/api` *(Production & Preview)*
- `VITE_ONESIGNAL_APP_ID=<public-OneSignal-app-id>` *(optional at runtime since the backend supplies `app_id` via `/api/push/identity/`, recommended for parity with `.env.example`)*

To verify or update them later:
1. Open Vercel (**`notifyhub` → Settings → Environment Variables**).
2. Trigger a **Redeploy** after any change so Vite bakes the value into the production bundle.
3. Keep `frontend/vercel.json` as configured: it serves client-side routes from `index.html` while serving `/OneSignalSDKWorker.js` directly with `Content-Type: application/javascript; charset=utf-8` and `Service-Worker-Allowed: /`.
4. Use the exact origin **`https://notifyhub-seven-iota.vercel.app`** for Render's `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` (and OneSignal's Web Push site configuration).

## Render backend and PostgreSQL

`render.yaml` is configured for **Render's Free tier** (`plan: free` for both `notifyhub-api` and `notifyhub-postgres`) for the assessment preview.

1. In the Render Dashboard choose **New → Blueprint**, connect **`Addiraj/notifyhub`**, and select [render.yaml](render.yaml). Confirm both resources show **Free (\$0/month)** before clicking **Apply**.
2. Because Render Free web services do **not** run `preDeployCommand` or provide interactive **Shell/SSH**, `startCommand` runs migrations and the idempotent trigger seed automatically on every deploy/start:

   ```sh
   python manage.py migrate --noinput && python manage.py seed_notifications && gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 60 --access-logfile -
   ```

   `seed_notifications` uses `get_or_create`, so repeated runs preserve existing trigger/template settings. For a production upgrade later, move `migrate && seed_notifications` back to `preDeployCommand` on a paid web service.
3. During Blueprint setup, set both origin settings to the exact live Vercel URL:
   - `CORS_ALLOWED_ORIGINS=https://notifyhub-seven-iota.vercel.app`
   - `CSRF_TRUSTED_ORIGINS=https://notifyhub-seven-iota.vercel.app`

   The Blueprint generates `SECRET_KEY` and wires `DATABASE_URL` automatically from `notifyhub-postgres`. Render's assigned hostname is accepted via `RENDER_EXTERNAL_HOSTNAME`.
4. Add provider secrets through Render's Environment page only (not source files): `WHATSAPP_ACCESS_TOKEN`, `PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_TEST_RECIPIENTS`, `BREVO_API_KEY`, `BREVO_FROM_EMAIL`, `BREVO_FROM_NAME`, `ONESIGNAL_APP_ID`, `ONESIGNAL_REST_API_KEY`, and `ONESIGNAL_IDENTITY_PRIVATE_KEY`. Set `ONESIGNAL_IDENTITY_VERIFICATION_ENABLED=true` only after enabling the feature in OneSignal. Keep `NOTIFICATION_PROVIDER_MODE=real`, `NOTIFYHUB_DEBUG=false`, `NOTIFYHUB_ENV=production`, and `TRUST_PROXY_SSL_HEADER=true`.
5. **Create the administrator account (no Shell on Free tier):** After `notifyhub-postgres` and `notifyhub-api` are live, open `notifyhub-postgres` → **Info → External Database URL**, copy it, and run `createsuperuser` interactively from your own PowerShell (never commit or paste the URL/password into chat):

   ```powershell
   $env:DATABASE_URL="postgresql://<from-render-external-database-url>"
   $env:NOTIFYHUB_DEBUG="false"
   $env:NOTIFYHUB_ENV="production"
   $env:SECRET_KEY="temp-cli-only-not-used-for-serving"
   $env:ALLOWED_HOSTS="localhost"
   $env:CORS_ALLOWED_ORIGINS="https://notifyhub-seven-iota.vercel.app"
   .venv\Scripts\python.exe backend\manage.py createsuperuser
   Remove-Item Env:DATABASE_URL, Env:SECRET_KEY
   ```

   Enter the admin email (use it for username too if prompted) and a strong password. Login on the frontend authenticates by email.
6. **Free-tier caveats:** Free web services sleep after 15 minutes (~30–60s cold start, which can exceed Axios's 45s timeout — open `<render-url>/api/ready/` once before demoing to wake it). Free PostgreSQL expires after 30 days.

## Environment variable checklist

| Name | Where | Notes |
| --- | --- | --- |
| `DATABASE_URL` | Render, generated from Render PostgreSQL | Production database connection; never put it in Vercel. |
| `SECRET_KEY` | Render, generated by Blueprint | Keep secret; rotate deliberately if exposed. |
| `NOTIFYHUB_ENV` | Render | `production`. |
| `NOTIFYHUB_DEBUG` | Render | `false`. |
| `ALLOWED_HOSTS` | Render | Explicit backend domain(s), no wildcard. Render runtime host is also accepted. |
| `CORS_ALLOWED_ORIGINS` | Render | Exact Vercel HTTPS origin(s), comma-separated. |
| `CSRF_TRUSTED_ORIGINS` | Render | Exact HTTPS UI/admin origin(s); no wildcard. |
| `TRUST_PROXY_SSL_HEADER` | Render | `true` for Render TLS termination. |
| `NOTIFICATION_PROVIDER_MODE` | Render | `real` for deployment. Never enable mock mode for live traffic. |
| Meta variables | Render | See `PROVIDER_SETUP.md`; include only currently valid account values. |
| Brevo variables | Render | Use a verified sender and API key with required API access. |
| OneSignal variables | Render | App ID, REST key, ES256 identity key, and verification flag. |
| `VITE_API_BASE_URL` | Vercel | Public API root ending in `/api`. |
| `VITE_ONESIGNAL_APP_ID` | Vercel | Public app ID only, no REST/identity secret. |

`backend/.env.example` and `frontend/.env.example` contain examples. Do not copy a local `.env` wholesale into either hosting dashboard; enter only the relevant values into the correct server-side or public build settings.

## OneSignal deployed-origin setup

1. Add the final Vercel HTTPS origin to OneSignal's Web Push site configuration and follow the app's current Web SDK setup.
2. Serve `https://<frontend-origin>/OneSignalSDKWorker.js`. It must return HTTP 200, JavaScript content, and the OneSignal service-worker code, not the app's HTML fallback.
3. Set the same app ID in Vercel `VITE_ONESIGNAL_APP_ID` and Render `ONESIGNAL_APP_ID`. Put REST and identity private keys only in Render.
4. Enable identity verification in OneSignal, set the backend enable flag to `true`, and redeploy the backend. Then sign in on the deployed frontend, explicitly enable notifications, and accept browser permission.
5. Register the same user in two browser profiles/devices to test Login push; the newly logging-in browser is not yet associated when the Login event dispatches. Check the intended browser for Logout push. Verify delivery in NotifyHub activity and OneSignal's delivery/diagnostic view; a provider-accepted response alone is not proof of receipt.

## Deployment verification

After each deploy, record the deployed commit/revision and run checks using actual URLs.

```powershell
$api = 'https://<render-api-host>'
$web = 'https://<vercel-frontend-host>'
Invoke-WebRequest "$api/api/health/" -UseBasicParsing
Invoke-WebRequest "$api/api/ready/" -UseBasicParsing
Invoke-WebRequest "$api/api/schema/" -UseBasicParsing
Invoke-WebRequest "$api/api/docs/" -UseBasicParsing
Invoke-WebRequest "$web/" -UseBasicParsing
Invoke-WebRequest "$web/dashboard" -UseBasicParsing
Invoke-WebRequest "$web/admin/settings" -UseBasicParsing
Invoke-WebRequest "$web/OneSignalSDKWorker.js" -UseBasicParsing
```

Confirm `/api/health/` returns `status: ok`, and `/api/ready/` returns both `status: ok` and `database: ok`; verify docs load; confirm deep links return the SPA (not 404); inspect the worker body/content type directly; and in browser DevTools confirm an API request has the expected HTTPS origin and CORS response headers. Confirm unauthenticated admin routes are denied and a normal user's admin APIs remain forbidden. Login, create a database-backed admin template, refresh the page, and verify it persists. Then inspect Logout records and perform a controlled logout.

For provider verification, first check `/api/provider-status/` while logged in as staff. It reports configuration separately from connectivity. Test email to a verified recipient, Web Push to an opted-in browser, and WhatsApp only after Meta approval and sandbox allowlisting. Record acceptance/failure/skipped status and independently verify actual receipt. Never repeat a send with an `unknown` outcome until provider-side activity has been checked.

After tests, update the live URL table in README, `PROGRESS.md`, `TEST_REPORT.md`, and the requirements checklist with the exact deployed revision and evidence. Record the walkthrough link only after the video is actually uploaded.

## Hosting limitations

- Free Render web compute spins down after 15 minutes and a cold start can take about one minute, longer than Axios's 45-second request timeout. Use an always-on plan for production responsiveness.
- Free Render PostgreSQL expires after 30 days. Use a durable plan and backups for persistent data.
- Notification sends happen synchronously in authentication requests. Provider timeouts add latency; the current implementation has no queue or automatic retry for ambiguous results.
- Render's `preDeployCommand` is available only for paid web services. The Render Blueprint migration step depends on that feature.
- A public multi-worker deployment needs a shared atomic rate limiter; default DRF throttles use process-local cache. Add a trusted edge/WAF limit and validate forwarded client IP handling.
- Meta approval, actual provider delivery, and deployed OneSignal browser subscription/receipt remain external verification items.
