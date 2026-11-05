# Architecture

This description reflects the locally inspected original source tree at `D:\servicepilot-pr2-test`. No verified Git revision was available, so it does not establish what is currently deployed.

## System overview

```text
Expo / React Native / TypeScript client
                 |
                 | JSON HTTP requests (`EXPO_PUBLIC_API_URL`)
                 v
          FastAPI application
                 |
                 | SQLAlchemy ORM
                 v
             PostgreSQL
```

The client uses React Native Web for its browser interface. `mobile/App.tsx` reads the API base URL from the public build-time variable `EXPO_PUBLIC_API_URL` and otherwise defaults to `http://localhost:8000`. The backend connects to PostgreSQL using the separate `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD` settings. The original source does not implement a `DATABASE_URL` connection path.

## Components

| Component | Source location | Responsibility |
| --- | --- | --- |
| Expo client | `mobile/` | Authentication and reset screens, ticket intake and workspace, status controls, and admin user list. |
| FastAPI API | `backend/app/main.py` | Health, registration, login, profile, password reset, ticket routes, and admin access control. |
| Data models | `backend/app/models.py` | `User`, `Ticket`, and `PasswordResetToken` SQLAlchemy models. |
| Schemas | `backend/app/schemas.py` | Request and response validation, ticket status/priority and user roles. |
| Database connection | `backend/app/database.py` | PostgreSQL engine and session setup from `DB_*` environment settings. |
| Email adapter | `backend/app/email_service.py` | SMTP send function used by password reset. It reads `SMTP_*` settings; its presence does not prove relay acceptance or message delivery. |
| Compose services | `docker-compose.yml` | Local PostgreSQL and API containers. |

## API overview

Routes are declared without a version prefix. Authenticated endpoints use bearer tokens.

| Method | Path | Purpose | Access |
| --- | --- | --- | --- |
| `GET` | `/health` | Return the API health response. | Public |
| `POST` | `/auth/register` | Register an account; newly registered accounts receive the `staff` role. | Public |
| `POST` | `/auth/login` | Verify credentials and issue an access token. | Public |
| `GET` | `/auth/me` | Return the signed-in user's profile. | Signed in |
| `POST` | `/auth/forgot-password` | Start recovery. Unknown accounts receive a generic response without token creation or email send. Matching accounts use the configured reset mode. | Public |
| `POST` | `/auth/reset-password` | Change a password using an eligible reset token. | Public with valid token |
| `POST` | `/tickets` | Create a support ticket. | Signed in |
| `GET` | `/tickets` | List tickets in the shared workspace. | Signed in |
| `PATCH` | `/tickets/{ticket_id}/status` | Update a ticket status. | Signed in |
| `GET` | `/admin/users` | List users. | Administrator role |

Ticket statuses are `open`, `in_progress`, `resolved`, and `closed`. Priorities are `low`, `medium`, `high`, and `urgent`. Roles are `staff` and `admin`.

## Data and initialization

- **User:** display name, email, password hash, role, and creation time.
- **Ticket:** title, description, requester name, optional requester email and phone, SMS-consent flag, priority, status, and timestamps.
- **Password reset token:** user reference, token hash, expiry, used-at timestamp, and creation time.

Password hashes and reset-token hashes are stored rather than clear-text values. Reset tokens expire and are single-use. The forgot-password route uses a generic public response to reduce account enumeration.

At application startup, `backend/app/main.py` runs `Base.metadata.create_all(bind=engine)`. This asks SQLAlchemy to create missing tables from the current model metadata; it is not a versioned schema migration system and does not replace one. No Alembic configuration or versioned migration history was found in the original source.

## Roles and account provisioning

Public registration always assigns `staff`. The admin user-list route checks for the `admin` role. No first-admin bootstrap, seed, CLI, or documented manual provisioning process was found. A fresh installation therefore has no repository-documented way to create its first administrator safely.

## Configuration boundary

The application reads `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `JWT_SECRET_KEY`, `PASSWORD_RESET_MODE`, and `APP_BASE_URL` in the relevant code paths. Compose supplies database, JWT, and reset-mode configuration. The `.env.example` file lists only `POSTGRES_PASSWORD`, while Compose additionally requires `JWT_SECRET_KEY`.

The email adapter reads `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_FROM_EMAIL`. The inspected Compose service does not pass SMTP variables to the API, so its local default Compose setup is not configured for SMTP delivery. Never place secrets in the Expo client's `EXPO_PUBLIC_*` settings.

Compose sets `PASSWORD_RESET_MODE` to local. In that mode, a matching account's reset request returns a local reset URL for development. The route's code-level fallback when the variable is absent is email mode. Neither local configuration proves the effective production value.
