# NotifyHub development instructions

- Treat REQUIREMENTS.md and the assignment PDF as requirements; keep PROGRESS.md factual and current.
- Never commit credentials or expose provider API secrets to the browser.
- Keep provider failures isolated, sanitize stored errors, use bounded network timeouts, and do not blindly retry ambiguous sends.
- New trigger definitions are configuration; their event sources must be explicitly implemented.
- Keep mock mode limited to explicitly enabled development/test settings; never report mock responses as real deliveries.
- Run relevant tests and document unverified integrations and deployment blockers.
