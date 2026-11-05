# Testing and checks

The commands below are defined by the original source project's package and CI files. No backend tests, frontend tests, type checks, builds, or production requests were run while reconciling these docs.

## Backend tests

From `backend/`, install the declared test extra and run pytest:

```powershell
python -m pip install -e ".[test]"
python -m pytest
```

The test suite covers health; registration and login validation; authentication and profile access; ticket authentication, creation, listing and status updates; role-protected admin listing; and password-reset send-path behavior, generic response for an unknown account, invalid/expired tokens, password update, and one-time token use. The reset email test exercises a mocked send function, not a live SMTP relay.

## Frontend checks

From `mobile/`:

```powershell
npm install
npm run typecheck
npm test
```

`npm run typecheck` invokes `tsc --noEmit`. `npm test` invokes `vitest run`; the checked-in `ticketUtils.test.ts` covers ticket search, status and priority filters, sorting, and pagination.

## Expo web export

From `mobile/`:

```powershell
npx expo export --platform web
```

This exports the app for web using the Expo CLI. The client reads `EXPO_PUBLIC_API_URL` at build time and otherwise defaults to `http://localhost:8000`. Setting it to a production address changes the API base embedded in the bundle; the export command does not contact that API or verify deployment. The original `package.json` does not define an `npm run build` script.

## Checks configured in GitHub Actions

`.github/workflows/ci.yml` runs on pushes and pull requests. It installs the backend test extra and runs `python -m pytest`, then installs mobile packages, runs `npm run typecheck`, and runs `npx expo export --platform web`. The workflow does not run the Vitest `npm test` script and is CI, not a deployment workflow.

## Results and production limits

- **Previously recorded passing results:** no verifiable test-result record was found in the inspected documentation/source materials for this reconciliation. CI configuration describes commands, not their latest outcome.
- **Not run for this documentation task:** backend pytest, Vitest, TypeScript type check, and Expo export.
- **Production verification:** a local test or web export cannot establish which revision is live, whether production configuration is correct, or whether SMTP accepts and delivers email. Those require separate, approved production checks.

When checks are run in a future change, record the command, working directory, date, and actual result. Do not describe configured checks as passing without an observed run.
