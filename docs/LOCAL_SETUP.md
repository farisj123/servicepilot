# Local setup

These steps apply to the original source tree. They do not configure a hosted production environment.

## Requirements

- Python 3.11 or newer for direct API development.
- Node.js 22.13 or newer and npm for the Expo client.
- Docker with Docker Compose for the local PostgreSQL and API services.
- Android Studio for an Android emulator or Xcode on macOS for an iOS simulator (optional).

## Start PostgreSQL and the API with Compose

From the project root in PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit the untracked root `.env` file locally. The checked-in `.env.example` contains `POSTGRES_PASSWORD`; `docker-compose.yml` also requires `JWT_SECRET_KEY`. Add a strong, locally generated JWT signing value to `.env`. Keep the file private and do not commit it. Compose selects local password-reset mode.

Start the database and API:

```powershell
docker compose up --build
```

The API is exposed on `http://localhost:8000`; PostgreSQL is exposed on port `5432`. The API runs `Base.metadata.create_all` at startup and needs a working database connection before it can finish starting. This initializes missing tables from model metadata; it is not a migration workflow.

When the API has started, open `http://localhost:8000/health`. A successful health response confirms the route responds, not that every operation or external service has been verified.

## Start the Expo client

In a second PowerShell terminal, from the project root:

```powershell
cd mobile
npm install
npm run start
```

Press `w` in the Expo terminal for web or `a` for Android. Alternatively, run the `web` script directly:

```powershell
npm run web
```

The client defaults to `http://localhost:8000`. For an Android emulator, the host machine is usually reached through `http://10.0.2.2:8000`; set `EXPO_PUBLIC_API_URL` in the client environment to that API address. Expo public variables are embedded in client output and must never contain secrets.

## Run the API directly (without Compose)

This option still requires a reachable PostgreSQL database. From the project root:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[test]"
uvicorn app.main:app --reload
```

Before starting Uvicorn, provide the database settings `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, and `DB_PASSWORD`, plus a strong `JWT_SECRET_KEY`, in the process environment. The original backend does not support `DATABASE_URL`. Use a secret manager or private local environment; do not put credentials in source files or client variables. The `SMTP_*` settings are needed only for the email-send path and are not supplied by the project Compose file.

## Environment variable names

This table lists names only; no secret values are included.

| Variable | Read by / supplied by | Purpose |
| --- | --- | --- |
| `POSTGRES_PASSWORD` | Compose and `.env.example` | Local PostgreSQL password used by the Compose configuration. |
| `JWT_SECRET_KEY` | Backend and Compose | Signs authentication tokens; required by Compose but omitted from `.env.example`. |
| `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD` | Backend / Compose | Separate PostgreSQL connection settings. |
| `PASSWORD_RESET_MODE` | Backend / Compose | Selects reset behavior. Compose sets `local`; the route's code fallback when absent is `email`. |
| `APP_BASE_URL` | Backend / Compose | Base address used to construct reset links. |
| `EXPO_PUBLIC_API_URL` | Expo client | Public API base URL included in the client bundle; never a secret. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL` | Backend email adapter | SMTP connection and sender configuration for password-reset email. Compose does not pass these into the API container. |

## Stop services

- Stop Expo with `Ctrl+C` in its terminal.
- Stop direct Uvicorn with `Ctrl+C` in its terminal.
- Stop the Compose services from the project root with:

  ```powershell
  docker compose down
  ```

This command does not request volume removal. Do not add `--volumes`/`-v` unless you intentionally want to remove local Compose data.

## Common setup problems

- **Compose reports a missing `JWT_SECRET_KEY`:** add a locally generated value to the private root `.env`; `.env.example` does not currently include it.
- **API fails during startup:** ensure PostgreSQL is running and the `DB_*` connection settings match the Compose database. Startup creates metadata tables and therefore requires database access.
- **Port 8000 or 5432 is already in use:** stop the other local service or resolve the port conflict before starting Compose.
- **Android app cannot reach the API:** use the emulator host address `http://10.0.2.2:8000` rather than the client's `localhost` default.
- **Web client cannot reach API:** confirm the API is running and that `EXPO_PUBLIC_API_URL` points to a reachable API origin. Restart Expo after changing the client environment.
- **Package/runtime mismatch:** check the documented minimum versions above and the repository's `AGENTS.md` setup notes.
