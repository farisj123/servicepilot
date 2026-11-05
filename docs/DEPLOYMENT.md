# Deployment and release boundary

This page records deployment-related facts found in the original source tree. It is not an Antideploy runbook and does not authorize or perform a release.

## What the original source contains

- `backend/Dockerfile` builds the API from Python 3.12 slim, installs the backend package, exposes port `8000`, and starts Uvicorn bound to `0.0.0.0:8000`.
- `docker-compose.yml` describes local PostgreSQL and API services for development.
- `.github/workflows/ci.yml` runs backend tests, a TypeScript type check, and an Expo web export on pushes and pull requests.
- The original tree contains no deployment workflow, Antideploy manifest, static hosting configuration, or deployment command. The CI workflow does not deploy.
- Startup calls `Base.metadata.create_all`; no versioned migration tool or history was found. Production schema changes need an independently reviewed migration plan; `create_all` should not be treated as that plan.

The source has an Expo web export command, `npx expo export --platform web` from `mobile/`, but no source-defined production API address, artifact upload method, static-host configuration, or release process. A generated local export does not prove the live site or API is working.

## Existing addresses and revision limits

The following URLs were supplied for the project:

- Frontend: [https://dist-2.antideploy.app](https://dist-2.antideploy.app)
- Backend: [https://backend-3.antideploy.app](https://backend-3.antideploy.app)

This documentation task did not make HTTP requests or inspect authenticated deployment metadata. The local source tree has no verified Git revision tying it to GitHub or to either live application. Therefore these addresses are reference information only; this document makes no claim that they are currently live or run this source revision.

## Separate deployment-copy note

The separate `D:\servicepilot-antideploy-upload` deployment copy contains additional configuration that is absent from the original source, including a prepared `mobile/dist-production` export, support for `DATABASE_URL`, and a Resend-based email implementation/configuration. Those details apply only to the inspected deployment-copy snapshot. Do not copy its environment-variable names, commands, packaging steps, or runtime assumptions into instructions for the original GitHub source unless they are independently confirmed there.

## Release information still needed

Before writing an operational production runbook, confirm the source revision used for each deployed component, the approved build/upload mechanism, the production API configuration, SMTP/email provider wiring, database migration process, and first-administrator provisioning procedure. Do not infer any of these from a local export or the URLs alone.
