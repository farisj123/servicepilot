# Security

Copyright (c) 2026 Faris Ali Javed.

- **Passwords**: PBKDF2-HMAC-SHA256, 600,000 iterations, unique random salt,
  constant-time verify. Plain passwords are never stored or logged.
- **Sessions**: random token in an `HttpOnly`, `SameSite=Lax` cookie
  (`Secure` when `HELPDESK_SECURE_COOKIES=1`, use behind HTTPS); only the
  token's SHA-256 hash is stored server-side; 12-hour expiry; rotated on login.
- **CSRF**: every mutating request needs `X-CSRF-Token` matching the CSRF
  cookie and, when logged in, the server-side session. Login/signup use an
  anonymous CSRF token from `GET /api/auth/csrf`.
- **Rate limiting**: login/signup limited per IP+email (default 10 / 15 min,
  env-configurable). In-memory — use a shared store behind multiple workers.
- **Validation**: email format, E.164 phone, password policy (10+ chars,
  upper/lower/number), ticket length limits, status/role allow-lists.
- **Authorisation**: users see only their own tickets; `agent`/`admin` see
  all; role changes and audit log are admin-only. Roles are never settable
  at signup (admins come from `HELPDESK_ADMIN_EMAILS` or an existing admin).
- **Headers**: CSP `default-src 'self'`, `X-Frame-Options: DENY`,
  `nosniff`, `Referrer-Policy: same-origin`, `Cache-Control: no-store` on API.
- **SQL**: parameterised queries only. **XSS**: UI renders user text with
  `textContent` only.
- **Secrets**: SMTP/Twilio credentials come from environment variables only
  (see `.env.example`); nothing is hardcoded. Login errors are generic and
  timing-equalised so they do not reveal whether an email exists.
- **Audit log**: signup, login success/failure, logout, ticket created /
  status change / created-via-chat, and role changes are recorded.

Production checklist: HTTPS + `HELPDESK_SECURE_COOKIES=1`, real SMTP/Twilio
env vars, back up the SQLite DB (or move to Postgres), shared rate-limit store.
