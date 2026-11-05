# ServicePilot — IT Service Desk

ServicePilot is a beginner portfolio project for learning IT support and IT service management. The source project contains an Expo client, a FastAPI API, and PostgreSQL-backed account and ticket workflows.

The documentation in this folder is reconciled against the local source tree at `D:\servicepilot-pr2-test`. That local tree could not be tied to a verified Git commit, so it should not be treated as proof of the exact GitHub or production revision.

## Implemented in the inspected source

- Register and sign in with role-based accounts.
- Create and work with shared support tickets, including status and priority, search, filters, sorting, and pagination.
- Password reset using hashed, expiring, single-use tokens. The backend includes an SMTP send path; successful real-world email delivery has not been verified.
- Administrator-only user listing. Registration assigns the `staff` role, and the repository does not document a safe first-administrator provisioning process.

SMS delivery, ticket email notifications, AI assistance, and a documented feature roadmap were not found in the inspected source. See [feature status](docs/FEATURES.md).

## Technology

| Area | Technology |
| --- | --- |
| Client | Expo, React Native, TypeScript, React Native Web |
| API | Python 3.11+, FastAPI, SQLAlchemy |
| Database | PostgreSQL, accessed through psycopg |
| Local orchestration | Docker Compose |
| Checks | pytest, TypeScript (`tsc`), Vitest, Expo web export |

## Local development

Required software and reproducible setup steps are in [Local setup](docs/LOCAL_SETUP.md). In brief, the project uses Python 3.11 or newer, Node.js 22.13 or newer with npm, and Docker Compose for the PostgreSQL-backed API. The checked-in `.env.example` contains `POSTGRES_PASSWORD` only; Compose also requires a locally chosen `JWT_SECRET_KEY` in the untracked root `.env` file.

The Expo client defaults to `http://localhost:8000` for its API. Its public `EXPO_PUBLIC_API_URL` setting can point to another API address; never put credentials in `EXPO_PUBLIC_*` variables.

## API and architecture

The API includes health, authentication, password recovery, ticket, and administrator routes. See [architecture and API reference](docs/ARCHITECTURE.md). FastAPI's interactive API documentation is available at `/docs` while the API is running.

## Testing

The repository provides backend pytest tests, frontend TypeScript checks, Vitest unit tests for ticket utilities, and an Expo web export. See [testing](docs/TESTING.md) for exact commands and which checks are included in GitHub Actions. No test or build result is implied by this documentation.

## Deployment and live addresses

The original source contains a backend Dockerfile and a GitHub Actions CI workflow, but no deployment workflow or Antideploy configuration. The addresses below were supplied as existing project URLs; this local source inspection does not verify that they are live or running this source revision:

- Frontend: [dist-2.antideploy.app](https://dist-2.antideploy.app)
- Backend: [backend-3.antideploy.app](https://backend-3.antideploy.app)

See [deployment notes](docs/DEPLOYMENT.md) for the source-supported boundary and the separate deployment-copy caveat.
