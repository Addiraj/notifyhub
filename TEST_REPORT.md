# NotifyHub QA audit

Original QA audit date: 30 December 2026. See [REQUIREMENTS_CHECKLIST.md](REQUIREMENTS_CHECKLIST.md) for PDF traceability. Real credentials were never printed or placed in the frontend.

## 31 December deployment-preparation addendum

- Backend: `python backend/manage.py test notifications` — **41 passed, 0 failed** on local SQLite (the PostgreSQL row-lock concurrency test is skipped on SQLite; the prior PostgreSQL run remains recorded in `SECURITY_REVIEW.md`). `makemigrations --check --dry-run` passed, `collectstatic --noinput` copied 163 files, and `pip check` reported no broken requirements.
- Production settings: `manage.py check --deploy` completed with the two documented HSTS subdomain/preload opt-in warnings. It used placeholder URLs/credentials and did not connect to a deployed database.
- Frontend: lint and TypeScript passed; Vitest **2 files / 4 tests passed**; Vite production build passed to a temporary ignored output directory with `--configLoader runner` because this Windows environment denied writes to Vite's `node_modules/.vite-temp`. The build output contains the OneSignal service worker. GitHub CI was added but has not run on GitHub.
- Provider evidence update: the user confirmed both Login and Logout emails arrived in the local environment. The latest WhatsApp Login state is `PENDING`, Logout WhatsApp has no template, and actual Web Push notification receipt is still unverified. Earlier 401 observations in this historical audit were not rechecked during deployment preparation.
- Added Render Blueprint, Vercel SPA/service-worker config, `DATABASE_URL` support, WhiteNoise/Gunicorn, `/api/ready/`, README deployment mapping, and `DEPLOYMENT_GUIDE.md`. No GitHub remote or connected GitHub/Render/Vercel credentials were available, so no service was provisioned and no live URL/production behavior is claimed.

## Environment and setup

- Main PostgreSQL database: migrations checked and default triggers seeded; no existing data was deleted. Created a local development administrator with a generated password in the ignored, access-restricted `backend/.env.dev-admin` file. No administrator credentials were added to source files or this report.
- Created a separate PostgreSQL database, `notifyhub_qa_20261230`, applied migrations and seeded triggers. Browser tests ran against Django on `127.0.0.1:8000` with `NOTIFYHUB_DEBUG=true` and `NOTIFICATION_PROVIDER_MODE=mock`, and Vite on `localhost:5173`. QA users, templates, events and logs belong to that isolated database.
- A separate Django process subsequently read 2 triggers, 6 templates, 27 events and 93 logs from the QA database. Counts are a snapshot and may increase when tests are rerun.
- The Playwright tests use the locally installed Chrome browser and the restricted administrator credentials file. They require the isolated QA backend to be started in mock mode; do not point this audit suite at a production database.

## End-to-end findings

| Scenario | Observed outcome |
| --- | --- |
| Administrator login and settings matrix | Passed in Playwright; both seeded rows and configured templates appeared. The six templates were created through the real API; one email template was edited and test-sent through the browser. |
| Login and logout, three channels | Passed with mocked provider HTTP responses in backend tests. Browser/API QA in explicit mock mode recorded email as `mocked`, WhatsApp as `skipped` because approval was not fabricated, and Web Push as `skipped` without a subscription. Neither is proof of real delivery. |
| WhatsApp submit and sync | Mocked provider-response tests cover pending, approved, rejected, revisions and ambiguous submissions. The mock-mode browser/API run correctly returned 503 for real submit/sync. Real Meta credential check returned HTTP 401; no real approval was established. |
| Six test sends | Six API operations ran against the QA administrator in mock mode; email returned `mocked`, and WhatsApp/Web Push returned `skipped`. No phone, email or browser receipt was verified. |
| Edit, disable, re-enable | Browser editing, mock test-send and toggle controls passed; API persistence and mock login dispatch were checked in Playwright. Backend mocked-provider tests check the changed email payload and that disabling email skips it while other providers continue, then re-enabling accepts it. |
| User login, logout and repeat logout | Normal-user UI login/logout and API repeat-logout rejection passed; tests also check that repeated logout does not create duplicate events. |
| Authorization and validation | Backend tests cover non-admin access, invalid login, duplicate registration and trigger/channel uniqueness. Added tests for malformed/unmapped variables. |
| Provider errors | Mocked tests cover missing credentials, expired/unauthorized WhatsApp token, rate limiting, pending/rejected WhatsApp, absent browser subscription, timeout and partial channel failure. OneSignal missing-ID response now records `unknown`. |
| CORS and Swagger | Allowed local frontend origin returned the expected CORS header; a different origin did not. Swagger HTML and schema returned HTTP 200. External Swagger UI asset loading was not separately verified. |
| Responsive layout | Playwright checked login at 1440px and 390px and the admin matrix at 390px for document overflow; this is not a full accessibility or device/browser audit. |

## Live, read-only provider checks

- Brevo account endpoint: HTTP 401. Credentials or account access must be corrected before a real email test.
- Meta phone-ID endpoint: HTTP 401. Credentials, token lifetime and permissions must be corrected before real template submission or sending. The configured phone ID has not been established as a sandbox sender.
- OneSignal app endpoint: HTTP 200. This verifies only that this API request was accepted; it does not verify web subscription, identity verification, configured frontend origin, push send or delivery.
- No real notification was sent or claimed delivered during the audit. Provider checks used bounded timeouts and no credential values were logged.

## Fixes made

1. Template serializer rejects unmapped placeholders, malformed placeholder syntax and named WhatsApp placeholders instead of saving a template that will fail at send time.
2. OneSignal responses without a message ID are recorded as `unknown` rather than definite failure, avoiding an unsafe assumption that a retry cannot duplicate a notification.
3. Vitest now limits discovery to frontend unit tests, avoiding a conflict with the new Playwright suite.

## Remaining bugs and blockers

1. **High — live delivery blocked:** Meta and Brevo returned HTTP 401. Verify fresh sandbox credentials, the Meta test phone/recipient allowlist and the Brevo verified sender. Do not substitute production WhatsApp credentials.
2. **High — real Web Push unverified:** configure the exact frontend origin and OneSignal identity verification, subscribe a real browser, and verify ownership, send and visible receipt. Account switching and permission-denial behavior still need real-browser/provider checks.
3. **High — assignment submission incomplete:** deployed Render/Vercel URLs, repository submission and narrated six-channel end-to-end video have not been verified.
4. **Medium — execution reliability:** delivery is synchronous, increases authentication latency on provider delays, and has no durable retry queue after a process crash. An unknown result must not be retried blindly.
5. **Medium — testing scope:** all six template creation and test-send interactions have not been exercised via browser; live receipt, wider device coverage, accessibility and concurrency need verification. Test-send accepts a registered user ID and real user values; arbitrary sample overrides are not implemented.
6. **Medium — session and deployment:** sessions are memory-only and reset on reload; production SPA fallback, exact CORS/HTTPS origin, service worker and multi-instance throttling remain deployment work.

## Commands and results

- `.\.venv\Scripts\python.exe backend\manage.py migrate --noinput` and `... seed_notifications`: passed on the configured database and again against the isolated QA database.
- Django runserver with `DB_NAME=notifyhub_qa_20261230`, `NOTIFYHUB_DEBUG=true`, `NOTIFICATION_PROVIDER_MODE=mock`: started for QA.
- `npm.cmd run dev -- --host 127.0.0.1 --port 5173 --strictPort --configLoader runner`: frontend started for QA.
- `npx.cmd playwright test --config playwright.config.cjs`: **3 passed, 0 failed**, isolated QA and system Chrome.
- `npm.cmd run lint`: passed; `npm.cmd run test -- --configLoader runner`: **3 passed, 0 failed**; `npm.cmd run build`: passed (includes TypeScript check).
- `python backend/manage.py test` from the repository root found **0 tests**; it was not treated as a pass. The explicit `python backend/manage.py test notifications --noinput` command ran the complete backend suite: **34 passed, 0 failed**.
- The first frontend run after installing Playwright failed because Vitest collected the Playwright spec; discovery was fixed and the rerun passed. An early QA admin-creation command failed due to its Python path, then succeeded after correcting the path and access permissions.
- Read-only Python `requests` checks against Brevo, Meta and OneSignal returned 401, 401 and 200 respectively. No sends were attempted with the failing credentials.
