# Implementation plan

1. Requirements and design: trace all six PDF pages, document schema, endpoints and blockers. Acceptance: traceability and plan exist.
2. Foundation: Django/DRF, Postgres configuration, React/Vite/TypeScript and pinned dependencies. Acceptance: clean installs and framework checks.
3. Authentication and domain: JWT registration/login/logout, roles, triggers, per-channel templates and migration constraints. Acceptance: authorization, validation and event tests.
4. Delivery: independently process enabled channels; implement Brevo, WhatsApp submission/status/send and OneSignal browser push, audited outcomes and safe timeout handling. Acceptance: isolated provider contract tests and sandbox integration with real accounts.
5. UI: responsive admin matrix, editing, toggling, test sends, trigger creation, user auth and browser subscription. Acceptance: build and browser workflow checks.
6. Release: OpenAPI, CI, deployment configuration, documentation and end-to-end delivery. Acceptance: deployed revisions and all six live trigger/channel combinations verified, with narrated recording.

Never equate provider API acceptance with confirmed recipient delivery. Avoid automatic retries after ambiguous send outcomes, which may duplicate notifications.
