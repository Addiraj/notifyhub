# Requirements and traceability

Source: Starclinch Backend Developer Assignment, six pages. Additional engineering and stack requirements come from the user's pasted request.

| PDF | Requirement | Planned evidence | Status |
| --- | --- | --- | --- |
| pp. 1?2, 4?5 | Database-driven triggers, one row per trigger; website event fires enabled channels | Trigger model, event dispatch, admin table | Pending |
| pp. 1?2, 4?5 | Per-trigger WhatsApp, email and browser push templates; create, edit, toggle and test from admin | Template API and dashboard | Pending |
| pp. 2?4 | WhatsApp sandbox template submission, approval sync and test to allowed recipient | Meta adapter and integration tests | Pending |
| pp. 2?3 | Free transactional email, verified sender and secret in environment; Brevo allowed | Brevo adapter | Pending |
| pp. 3?5 | OneSignal browser subscription and web push; no mobile push | Browser SDK and server adapter | Pending |
| pp. 4?6 | Two working triggers and three working channels each; edit and toggle tested | Login/logout end-to-end runs | Pending; provider credentials required |
| p. 5 | Django on Render, frontend on Vercel, variable mappings stored | Deployment configuration, schema | Pending |
| pp. 5?6 | Repo, live URLs, README and narrated end-to-end walkthrough | Submission artifacts | Pending; accounts and human recording required |

The PDF examples of inactivity and order events are examples, not implemented event sources. Registering a trigger does not implement its event source. The pasted request additionally specifies authentication, authorization, delivery audit, safe failure handling, tests, deployment configuration and the detailed stack.
