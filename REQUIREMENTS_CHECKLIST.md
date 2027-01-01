# StarClinch assignment requirements checklist

Audit date: 1 January 2027. Source: the six-page original assignment PDF. The PDF's example events beyond login and logout illustrate extensibility; they do not become event sources merely by creating a trigger row. Status distinguishes an implemented feature, a mocked test, and actual end-user delivery.

| PDF requirement | Status and evidence |
| --- | --- |
| One admin table, trigger rows, WhatsApp/email/web-push columns | Implemented; Playwright opened the matrix and checked the seeded rows on desktop and mobile. |
| Add trigger rows; new event types can be supported | Configuration creation implemented. Only login and logout have event sources. Other event sources need application code or scheduling. |
| Per-cell create, edit, on/off and test send | Implemented. Six templates and test-send APIs exercised in the isolated QA database; one email editing, test-send and toggle flow was browser-tested. |
| WhatsApp Cloud API sandbox, test number and recipient, templates managed from admin | Adapter, submit/sync controls and allowlist implemented. Permanent System User token configured on Render; both Login and Logout WhatsApp templates submitted live and currently `PENDING` Meta approval. Real WhatsApp send/delivery pending approval. |
| Free transactional email with verified sender and key in environment | Brevo adapter implemented and verified live on Render + Vercel (after Brevo IP authorization); user confirmed Login and Logout email receipt on the deployed app. |
| OneSignal web-only push and browser subscription | SDK/service worker, ES256 identity verification (`ONESIGNAL_IDENTITY_VERIFICATION_ENABLED=true` on Render), and Vercel origin configured. User verified Web Push working for both Login and Logout on the deployed app. |
| Template text, variable mappings and toggle persisted | PostgreSQL API and separate-process read verified persistence. Backend rejects unmapped or malformed placeholders; actual provider delivery remains unverified. |
| Two real event sources, each capable of all three channels | Login and logout implemented. Email Login/Logout receipt was confirmed locally by the user; WhatsApp approval/send and Web Push receipt are not verified. |
| Task A: first trigger's phone, email and browser receive messages | **Partially complete:** local Login email receipt confirmed; WhatsApp remains pending and browser push receipt is unverified. |
| Task B: second trigger with distinct messages and three working channels | Distinct Logout email was received locally; WhatsApp template is not configured and Web Push receipt is unverified. |
| Task C: edit, test, turn off and on | Browser interaction and mocked/API coverage confirm persistence, changed email provider payload, skipped disabled channel, other channels continuing, and re-enabled email. Real delivery is not verified. |
| Task D: explain triggers, channels, admin templates and web push | Explanations below; a human candidate's no-notes explanation cannot be assessed by an automated test. |
| Django backend deployed on Render and frontend on Vercel | Deployed and verified: Render API `https://notifyhub-api-q32n.onrender.com` (Free tier + PostgreSQL) and Vercel SPA `https://notifyhub-seven-iota.vercel.app`. `/api/health/`, `/api/ready/`, `/api/schema/`, `/api/docs/`, CORS, SPA fallback, `/OneSignalSDKWorker.js`, and hosted admin login verified. |
| GitHub repository, live URLs and short README with administrator access, triggers and environment variables | Public repo pushed at `https://github.com/Addiraj/notifyhub` with passing GitHub Actions CI (`frontend` + `backend` PostgreSQL 16). README documents setup, triggers, env vars, and live URLs (never store admin credentials in a public README). |
| Narrated end-to-end video with receipts on all three channels and a shareable link | Shareable Google Drive folder link added to README (`https://drive.google.com/drive/folders/1PG_LSKXO6xonqhf92FJIkFXB8c-2456k`). Video contents were not reviewed by automated tools; WhatsApp delivery remains pending Meta approval. |

For Task D: a **trigger** is an event or condition that starts a notification, such as a password reset, order placement or inactivity for a week. The channels are WhatsApp, email and browser web push. Managing templates centrally lets administrators configure each event and channel in one place while the backend handles provider APIs. Web push is a notification delivered to a subscribed browser; this project does not implement native iOS or Android push.
