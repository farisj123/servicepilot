# Architecture

Copyright (c) 2026 Faris Ali Javed.

```
Browser (responsive dashboard, static HTML/CSS/JS)
  │  session cookie (HttpOnly) + X-CSRF-Token header
  ▼
FastAPI app (helpdesk.web.create_app)
  ├── auth.py       PBKDF2 hashing, validation (email/phone/password)
  ├── store.py      SQLite: users, sessions, tickets, notifications, audit_log
  ├── classifier.py explainable category/priority/confidence + evidence
  ├── knowledge.py  first-line suggested resolutions
  ├── assistant.py  chat assistant (safe, explainable, can create tickets)
  └── notify.py     SMTP email + Twilio SMS (env-configured) or in-app outbox
CLI (helpdesk.cli) ──▶ classifier
```

## Roles
- **user** — own tickets, stats, notifications.
- **agent** — all tickets (triage/solve), stats across the desk.
- **admin** — agent rights + role management + audit log.
Admins are bootstrapped from `HELPDESK_ADMIN_EMAILS`; signup cannot self-assign a role.

## API
| Endpoint | Method | Purpose |
|---|---|---|
| `/`, `/login`, `/signup`, `/dashboard` | GET | Web UI |
| `/api/health` | GET | Health check |
| `/api/auth/csrf` | GET | Anonymous CSRF token |
| `/api/auth/signup` `/login` `/logout` `/me` | POST/POST/POST/GET | Auth (name, email, phone, password) |
| `/api/tickets` | POST/GET | Create ticket (AI triage + notify) / list, search `?q=&status=&category=` |
| `/api/tickets/{id}` | GET/PATCH | View / mark `open` or `solved` (solved notifies owner) |
| `/api/assistant/chat` | POST | Chat answer; `create_ticket:true` saves a ticket |
| `/api/stats` | GET | Dashboard counts by status/category |
| `/api/notifications` | GET | Email/SMS outbox (sent / logged / failed) |
| `/api/admin/audit`, `/api/admin/users/{id}/role` | GET/PATCH | Admin only |
| `/api/classify`, `/api/classify/batch` | POST | Authenticated triage without saving |
| `/docs` | GET | Interactive OpenAPI documentation |

## Design principles
1. **Explainable first** — every result lists matched keywords and priority reasons.
2. **Human in the loop** — confidence below 0.45, or any Security ticket, routes to a human.
3. **Safe defaults** — suggestions never ask for passwords or bypass security controls;
   the chat assistant refuses such requests.
4. **No real data** — sample tickets are synthetic. **Secure by default** — see SECURITY.md.
