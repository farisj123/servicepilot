# IT Pilot — IT Helpdesk

A portfolio project by **Faris Ali Javed** (MSc Information Technology, University of Derby) showing how trustworthy, human-centred technology can support an IT service desk — without replacing the human analyst.

The hosted IT Pilot version adds a professional landing page with an animated
intro video, separate sign-in / sign-up / forgot-password pages with recovery
codes sent by automated email API to the registered address, live ticket
statistics graphs, ticket attachment media (screenshots, photos, videos, PDFs),
an assistant for user queries, email and phone ticket-status updates, weather
for where the user operates, and Google / Trustpilot review panels. This
repository contains the runnable FastAPI implementation of the core helpdesk.

It classifies an incoming IT ticket, estimates priority, suggests a first-line resolution from a small knowledge base, and explains *why* it made that suggestion, so an analyst can accept, edit, or reject it.

> Research link: this project connects to my PhD interest in trustworthy AI for IT service management and cyber-secure digital public services. The design principle throughout is **human oversight**: the system recommends, the person decides.

## What it does

- **Secure login & signup** — name, email, phone, password (PBKDF2-hashed),
  HttpOnly session cookie, CSRF protection, rate limiting
- **Roles** — user / agent / admin, dashboard stats, ticket search & filters, audit log
- **Tickets that get solved** — submit an issue, AI classifies it and suggests a
  solution, ticket is saved `open`; only an admin/agent can mark it `solved` (owner can reopen), full history kept
- **Email + SMS updates** — on ticket created/solved via SMTP/Twilio env config,
  otherwise logged to the in-app notification outbox
- **Free unlimited Web Push + Telegram updates** — browser notifications
  (VAPID; keys generated once server-side and stored in the database if
  `VAPID_PUBLIC_KEY`/`VAPID_PRIVATE_KEY` env vars are absent) via the
  **Enable notifications** button in Profile & security, plus Telegram
  Bot API messages when `TELEGRAM_BOT_TOKEN` is set and the user links
  their chat ID in Profile. Ticket created/solved/reopened and recovery
  codes go to subscribed devices. No per-message charge on either.
- **AI chat assistant** — answers IT questions with evidence, can create a ticket
  from chat, refuses unsafe requests, routes security issues to a human
- **Professional responsive dashboard** — ticket cards, status/priority badges, accessible

- **Ticket classification** — Password / Account, Microsoft 365, Network, Hardware, Software, Security, Access Request, or Other
- **Priority estimation** — Low / Medium / High / Critical, based on urgency and impact keywords (e.g. "whole office", "cannot work", "security breach")
- **Suggested resolution** — first-line steps from a built-in knowledge base
- **Explainability** — every result lists the keywords that triggered the category and priority
- **Confidence score** — so low-confidence tickets are routed straight to a human
- **CLI** — analyse one ticket, or a batch from a JSON file

Core classifier: pure Python 3.10+ standard library. Web app: FastAPI + vanilla HTML/CSS/JS.

## Web app (dashboard + API)

```bash
pip install -r requirements.txt
cp .env.example .env   # optional: SMTP / Twilio / admin emails (never commit .env)
PYTHONPATH=src uvicorn helpdesk.web:app --reload
# open http://127.0.0.1:8000  → sign up, submit a ticket; an admin/agent solves it
# API docs: http://127.0.0.1:8000/docs
```

**Persistent data:** set `DATABASE_URL` to a Postgres connection string
(e.g. a free Neon database) and all data — registered users, sessions,
tickets, attachments, reviews, chat history, notifications, password
resets and the audit log — is stored in Postgres and survives redeploys
and restarts. Without it, a local SQLite file is used (fine for demos;
ephemeral on free hosts such as Render). `GET /api/health` reports
`database` and `persistent`. Never commit a real `DATABASE_URL`.

Without SMTP/Twilio configured, notifications are logged to the in-app
outbox shown on the dashboard — the demo works with zero configuration.
See [docs/SECURITY.md](docs/SECURITY.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

Or with Docker: `docker build -t ai-it-helpdesk . && docker run -p 8000:8000 ai-it-helpdesk`

API example:

```bash
# Authenticated endpoints need the session cookie + X-CSRF-Token header
# (the web UI handles this); see /docs for the full API.
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/RESEARCH.md](docs/RESEARCH.md).

## CLI quick start

```bash
cd ai-it-helpdesk
python -m helpdesk.cli "I forgot my password and cannot log in to Microsoft 365"
```

If the package is not installed, run with `PYTHONPATH=src`:

```bash
PYTHONPATH=src python -m helpdesk.cli "The office Wi-Fi is down and nobody can work"
PYTHONPATH=src python -m helpdesk.cli --file examples/sample_tickets.json
```

Example output:

```json
{
  "category": "Network",
  "priority": "Critical",
  "confidence": 0.7,
  "matched_keywords": ["wi-fi"],
  "priority_reasons": ["nobody can work", "down", "office"],
  "suggested_resolution": "Check the access point / switch status, confirm scope (one user or whole area), restart the access point if safe, and escalate to network support with the affected location.",
  "route_to_human": false
}
```

## Run the tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

## Project structure

```
ai-it-helpdesk/
├── README.md
├── pyproject.toml
├── examples/
│   └── sample_tickets.json
├── src/
│   └── helpdesk/
│       ├── __init__.py
│       ├── classifier.py    # category + priority + confidence
│       ├── knowledge.py     # first-line resolution knowledge base
│       └── cli.py           # command-line interface
└── tests/
    └── test_classifier.py
```

## Design decisions

1. **Explainable first.** A black-box label is not enough on a service desk. Every prediction returns its evidence.
2. **Human in the loop.** Confidence below 0.45, or any Security ticket, is flagged `route_to_human: true`.
3. **No invented data.** Sample tickets are synthetic and labelled as such. No real user or employer data is included.
4. **Safe defaults.** Suggested steps never ask for a user's password and never instruct bypassing security controls.

## Roadmap

- [ ] Train a small scikit-learn model (TF-IDF + logistic regression) and compare it with the rule-based baseline
- [x] Web dashboard + REST API (FastAPI) with explainable recommendations
- [x] Secure login/signup, roles, ticket lifecycle, email/SMS notifications, AI chat assistant, audit log
- [ ] Accept / edit / reject feedback in the dashboard
- [ ] Log analyst feedback to measure accuracy over time
- [ ] Add ServiceNow / Jira ticket import format

## Author

Faris Ali Javed — IT Support Engineer / Service Desk Analyst, MSc Information Technology (Merit), University of Derby; ITIL Foundation Version 5; Microsoft 365, Active Directory, ServiceNow.

## Licence

MIT — see `LICENSE`.
