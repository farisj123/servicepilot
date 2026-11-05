# Feature status

This inventory is based on files in the locally inspected original source tree (`D:\servicepilot-pr2-test`). It describes code and tests, not a verified GitHub revision or live production behavior.

## Implemented in source

| Feature | Evidence | Limits |
| --- | --- | --- |
| Health endpoint | `GET /health` and `backend/tests/test_health.py`. | API startup also initializes database metadata, so a healthy route after startup does not mean a database-independent deployment. |
| Account registration and sign-in | `/auth/register`, `/auth/login`, `/auth/me`; backend tests cover registration, duplicate email, password validation, login, and authenticated profile. | Registration assigns every new account the `staff` role. |
| Role checks and admin user list | `/admin/users` depends on an admin-role check; tests cover denial for staff and access for an admin. | No first-admin provisioning procedure was found. |
| Ticket intake and shared workspace | Create/list/status routes and tests for authentication, creation, listing, status validation, not-found behavior, preserving details, and shared visibility. | The tests establish the tested API behavior, not production operation. |
| Ticket workspace controls | Client and `ticketUtils.test.ts` implement text search, status/priority filters, sort order, and pagination. | Client unit tests cover ticket utility logic; they do not verify API or production integration. |
| Password reset | Request/reset routes and tests cover the send-function path, generic unknown-account response, invalid/expired tokens, password change, and single use. Tokens are stored as hashes. | The email adapter uses SMTP. A mocked send-path test does not demonstrate real SMTP acceptance or delivery. Compose uses local reset mode and does not pass SMTP settings into the API. |

## Incomplete or operationally unverified

- **Real password-reset email delivery:** The source contains an SMTP send function and route call path. The local Compose configuration fixes reset mode to `local`, while the mailer configuration is not passed through Compose. SMTP service acceptance and recipient delivery have not been established.
- **Administrator onboarding:** Authorization for the admin route exists, but registration creates staff accounts and no first-admin bootstrap or documented safe provisioning process was found.
- **Production behavior and source parity:** Local tests and code inspection do not establish which revision runs at any supplied live URL or whether production integrations work.
- **Database evolution:** Startup uses `Base.metadata.create_all`; no versioned migration framework/history was found. This is not a schema migration process.

## Not found in the inspected source

- SMS sending or SMS notification integration. A ticket can store a phone number and SMS-consent flag, but that is not message delivery.
- Ticket-created, ticket-updated, or other ticket email notifications.
- AI-assisted ticket handling.
- A roadmap defining future/planned features.

Items absent from source are not presented as planned. A project owner would need to define and approve a roadmap before labeling them planned features.
