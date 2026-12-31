# NotifyHub deployment guide

Target topology: Django REST API and PostgreSQL on Render; React + Vite static frontend on Vercel. The repository is prepared for deployment, but neither service has been created and no URL is live. Complete all dashboard steps below; do not report success until the final checks pass.

## Before provisioning

1. Review [SECURITY_REVIEW.md](SECURITY_REVIEW.md). The default DRF throttle cache is process-local, so add a trusted shared atomic edge/API rate limiter before public production traffic. Provider delivery is synchronous and has no durable queue or delivery receipt webhook.
2. Choose paid/always-on Render web compute and a durable PostgreSQL plan for a public production service. Render Free web services sleep after 15 minutes and may take about a minute to start; Free PostgreSQL expires after 30 days. This app's frontend request timeout is 45 seconds. A free service/database can be used for a short-lived assessment preview only, with that limitation stated.
3. Ensure provider accounts are ready. Meta Login remains pending in the current evidence; WhatsApp sends will be skipped until approval. The Logout WhatsApp template has not yet been configured. Do not disable backend provider checks or claim delivery while Meta review is pending.
4. Make sure no `.env` values are in source control. Never send backend provider secrets through Vercel or put them in `VITE_*` variables.

## GitHub source repository

There is currently no Git metadata or remote in this workspace, and no GitHub authentication connector is available to this session. Create a private GitHub repository and use GitHub Desktop or these commands from PowerShell after reviewing the staged files:

```powershell
git init -b main
git status --short --ignored
git add .gitignore AGENTS.md DESIGN.md IMPLEMENTATION_PLAN.md README.md REQUIREMENTS.md REQUIREMENTS_CHECKLIST.md PROGRESS.md PROVIDER_SETUP.md SECURITY_REVIEW.md TEST_REPORT.md DEPLOYMENT_GUIDE.md render.yaml openapi.yaml .github backend frontend
git status --short
git diff --cached --check
git diff --cached --name-only
git diff --cached -- backend/.env backend/.env.dev-admin frontend/.env
git commit -m "Prepare NotifyHub for Render and Vercel deployment"
git remote add origin https://github.com/<YOUR_GITHUB_ACCOUNT>/<YOUR_PRIVATE_REPO>.git
git push -u origin main
```

The final diff command should show no secret contents; ignored `.env` files should not be staged. If a secret appears in staged files or history, stop and rotate it. `render.yaml`, `.github/workflows/ci.yml`, source code, migrations, tests, examples, and documentation should be committed. `node_modules`, `.venv`, databases, caches, local secrets, and generated build output should not.

GitHub Actions runs automatically on push and pull request. Wait for both backend and frontend jobs to pass before connecting the repository to hosting.

## Vercel frontend

1. Import the GitHub repository as a new Vercel project. Set **Root Directory** to `frontend`; use the Vite preset, **Install Command** `npm ci`, **Build Command** `npm run build`, and **Output Directory** `dist`.
2. Set build environment variables for Preview/Production as applicable:
   - `VITE_API_BASE_URL=https://<render-api-host>/api`
   - `VITE_ONESIGNAL_APP_ID=<public-OneSignal-app-id>`
3. Deploy once to obtain the final HTTPS hostname. If the Render hostname or API URL is not known yet, set `VITE_API_BASE_URL` again after the API exists and redeploy. Do not substitute localhost in a production environment.
4. `frontend/vercel.json` serves client-side routes from `index.html` while checking the built file system first. It adds JavaScript content type and a root service-worker scope to `/OneSignalSDKWorker.js`. The source is `frontend/public/OneSignalSDKWorker.js`, so Vite must copy it to `dist/OneSignalSDKWorker.js`.
5. Record the exact deployed frontend origin, such as `https://<project>.vercel.app`. Use that exact value for Render `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS`; include a custom domain only after it has been assigned.

## Render backend and PostgreSQL

1. In the Render Dashboard choose **New → Blueprint**, connect the GitHub repository, and select its `render.yaml`. Review the Blueprint plan and resource retention/cost. The file declares `notifyhub-api`, `notifyhub-postgres`, a generated Django `SECRET_KEY`, PostgreSQL `DATABASE_URL`, `collectstatic`, a pre-deploy migration/seed step, and `/api/ready/` health checks.
2. Use a paid Render web service if you rely on `preDeployCommand`; Render only runs that command for paid web services. The Blueprint command is:

   ```sh
   python manage.py migrate && python manage.py seed_notifications
   ```

   The seed command uses `get_or_create`, so repeated runs preserve existing trigger/template settings. For a manual migration window, back up the production database first, run `python manage.py migrate` from the Render service Shell, verify the result, then deploy/start the service. Do not run a schema-destructive migration against production without a tested backup/rollback plan.

3. During Blueprint setup, set the exact HTTPS Vercel origin for both `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS`. The Blueprint generates `SECRET_KEY` and obtains `DATABASE_URL` from its Render PostgreSQL resource. Render's host is allowed from the service's trusted `RENDER_EXTERNAL_HOSTNAME` in addition to the explicit host setting.
4. Add provider secrets through Render's Environment page only (not source files): `WHATSAPP_ACCESS_TOKEN`, `PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_TEST_RECIPIENTS`, `BREVO_API_KEY`, `BREVO_FROM_EMAIL`, `BREVO_FROM_NAME`, `ONESIGNAL_APP_ID`, `ONESIGNAL_REST_API_KEY`, and `ONESIGNAL_IDENTITY_PRIVATE_KEY`. Set `ONESIGNAL_IDENTITY_VERIFICATION_ENABLED=true` only after enabling the feature in the OneSignal app. Set `NOTIFICATION_PROVIDER_MODE=real` for a real deployment. The Blueprint declares real mode.
5. Ensure `NOTIFYHUB_DEBUG=false`, `NOTIFYHUB_ENV=production`, and `TRUST_PROXY_SSL_HEADER=true` remain set for Render's TLS-terminating proxy. Do not set wildcard hosts or CORS origins. Configure custom backend domains in Render and include them in `ALLOWED_HOSTS`.
6. After the first successful backend deploy, open **Shell** for `notifyhub-api` and run `python manage.py createsuperuser` interactively. Use a unique password and do not put it in the shell command, Blueprint, CI, or repository. Login uses the account email. `seed_notifications` has already created Login and Logout.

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
