# Campus Sports Booking backend

FastAPI exposes the HTTP API for the campus facility catalog, availability,
bookings, equipment rentals, subscriptions, and notifications. The application
uses Python 3.12+, Pydantic, SQLAlchemy, psycopg, and PostgreSQL. The separate
React frontend consumes the JSON API. [Frontend repository](https://github.com/Superdev-IP/sports-booking-frontend)

## Local setup

Install Python 3.12, uv, and PostgreSQL with the `createdb` and `psql` clients.
CI uses PostgreSQL 16. Run the commands from this repository's root.

1. Install the locked dependencies and prepare local configuration.

   ```sh
   uv sync --locked --python 3.12
   cp -n .env.example .env
   ```

2. Create an empty UTF-8 database as a PostgreSQL role with permission to create
   it. Load the schema as the application role or a role that grants the
   application access to the resulting tables and sequences.

   ```sh
   createdb --host=localhost --username=postgres --encoding=UTF8 sports
   psql --host=localhost --username=postgres --dbname=sports \
     --set=ON_ERROR_STOP=1 --file=migrations/bootstrap.sql
   ```

   Replace the host, role, and database name as needed. The bootstrap creates
   the complete schema through migration 003. On an existing installation, apply
   the pending numbered migrations with `psql` in order. [Bootstrap](migrations/bootstrap.sql) ·
   [001](migrations/001_facility_details.sql) · [002](migrations/002_booking_rules.sql) ·
   [003](migrations/003_member_workflows.sql)

3. Edit `.env` and start the API.

   | Variable | Purpose |
   | --- | --- |
   | `DATABASE_URL` | SQLAlchemy connection URL in the form `postgresql+psycopg://USER:PASSWORD@HOST:PORT/DB`. |
   | `SECRET_KEY` | Set a random JWT signing secret for the environment. |
   | `CORS_ORIGINS` | JSON array of allowed frontend origins, such as `["http://localhost:5173"]`. Include the browser's exact scheme, host, and port. |
   | `ENABLE_API_DOCS` | Enables Swagger, ReDoc, and OpenAPI. Defaults to `false`. The local example enables it for development. |
   | `STUDENT_DISCOUNT_PERCENT` | Facility charge discount for students, from 0 to 100. Defaults to 0. |
   | `CANCELLATION_NOTICE_MINUTES` | Advance notice for member cancellation. Defaults to 0. |
   | `WAITLIST_OFFER_MINUTES` | Maximum offer duration. Defaults to 60. |

   ```sh
   uv run --locked uvicorn src.main:app --reload
   curl --fail http://127.0.0.1:8000/api/v1/facilities
   ```

   With `ENABLE_API_DOCS=true`, Swagger UI is at `http://127.0.0.1:8000/docs`
   and the OpenAPI document is at `/openapi.json`. A fresh database returns
   an empty catalog until an administrator creates facilities.

### First administrator

Register a local account through the frontend or `POST /api/v1/auth/register`.
Registration creates a `STUDENT` account. A database operator can assign the
administrator role by running the following against the app database, using
the registered email address. Sign in as that account to use the admin screens.

```sql
UPDATE utilizatori
SET rol = 'ADMINISTRATOR'
WHERE email = 'admin@example.com';
```

## Repository structure

| Path | Responsibility |
| --- | --- |
| `src/main.py` | FastAPI app, router registration, CORS, and the periodic waitlist task. |
| `src/api/` | HTTP routes and authentication dependencies. `services.py` handles equipment, subscriptions, waitlists, and notifications. |
| `src/core/`, `src/db/` | Settings, password hashing and token signing, SQLAlchemy engine and request-scoped sessions. |
| `src/models/` | PostgreSQL table mappings in `domain.py` and API request and response schemas in `schemas.py`. |
| `src/services/` | Facility operations, availability, pricing and booking, waitlist offers, membership benefits, and notification records. |
| `src/mcp_server.py` | MCP tools that delegate to the same REST API. |
| `migrations/`, `tests/` | SQL setup and upgrades, REST integration tests, and MCP tests. |

```mermaid
flowchart LR
    Browser[React frontend] --> API[FastAPI routes]
    Client[MCP client] --> MCP[stdio MCP server]
    MCP --> API
    API --> Services[Business services]
    Services --> DB[(PostgreSQL)]
    Worker[Waitlist task] --> Services
```

Protected routes resolve the user from the Bearer token and check the current
database role or resource ownership. Pydantic validates requests and serializes
responses. Booking services use SQLAlchemy transactions to keep state changes
and their notification records together.

## API and workflows

All paths below are relative to `/api/v1`. Swagger lists exact methods and
payloads.

| Area | Routes and behavior |
| --- | --- |
| Accounts | `/auth/register`, `/auth/login`, and `/auth/me`. Login issues a two-hour JWT. |
| Facilities | `/facilities` exposes the catalog. `/facilities/{id}/availability?week=YYYY-MM-DD` returns free, occupied, and unavailable intervals. Administrators manage facility records, weekly hours, and priority order. |
| Bookings | `/bookings/types` lists categories for the current role. `/bookings/quote` estimates cost. `/bookings` creates a booking or lists the member's own records. Member and admin cancellation have separate endpoints. |
| Equipment | `/equipment` exposes the inventory. Administrators add items and update rates and stock. |
| Waitlist | `/waitlist` lets members join or view their queue entries. A member can withdraw an entry, quote an active offer, and accept it. |
| Subscriptions | `/subscriptions` lists active plans. Members enroll and manage their own memberships. Administrators publish, edit, or retire plans. |
| Notifications | `/notifications` lists the member's latest inbox entries. `/notifications/{id}/read` marks an entry as read. |

- **Availability and roles.** Weekly hours use `Europe/Bucharest` and weekdays
  run from Monday (0) to Sunday (6). A facility marked available with
  `openingHours: null` is open all day. Booking timestamps are stored as UTC
  without an offset. Students and external users can request external bookings,
  teachers can also request teaching bookings, and administrators can request
  all categories. Group leaders can view availability.
- **Pricing and confirmation.** Quotes prorate facility and equipment rates
  by duration. The highest applicable student or active membership discount
  reduces the facility charge. Confirmation rechecks availability, stock, and
  the reviewed quote when supplied. Lower-priority booking requests require
  acknowledgment where the facility has a priority order. Confirmed bookings
  keep their slots. Database row locks coordinate competing confirmations.
- **Cancellation and waitlist.** Members can cancel a future booking before
  its configured cancellation deadline. Administrators can cancel until the booking
  starts. Offers follow facility priority and then queue order, holding the
  facility until expiry or slot start, whichever comes first. A declined or
  expired offer frees the slot for the next member. Offers cover the facility
  and use a fresh quote. The app checks the queue every 30 seconds and on
  relevant member requests.
- **Memberships and notifications.** Activation snapshots plan terms and
  starts the membership immediately. Its benefits apply to bookings wholly
  within the active period. Payment collection is outside this workflow.
  Confirmations, cancellations, offer events, and relevant schedule changes
  appear in the in-app inbox.

## MCP

With the API running, configure your MCP client to start
`uv run python -m src.mcp_server` from this repository over stdio.
`CAMPUS_API_URL` defaults to `http://127.0.0.1:8000/api/v1`. Set
`CAMPUS_ACCESS_TOKEN` in the MCP process environment to the `accessToken`
returned by login for member tools. Public tools cover facility listings,
availability, and subscription plans. Member tools use the same ownership and
role checks as HTTP clients. Use HTTPS for protected requests to remote
servers and restart the MCP process with a fresh token when it expires.

## Tests and troubleshooting

```sh
uv run --locked pytest -ra
```

Set `TEST_DATABASE_URL` to a disposable PostgreSQL database whose role can
create and drop schemas to include the database tests. They exercise both
bootstrap and numbered upgrades, booking concurrency, roles, prices,
cancellations, waitlists, and memberships. The MCP tests also check the stdio
handshake. With no test URL, pytest skips the database cases. CI runs on pushes
to `main` and PRs targeting `main`. [Backend CI](.github/workflows/ci.yml)

- If the API reports a missing relation or column, verify that
  `DATABASE_URL` points to the database where you loaded the schema.
- If a browser reports a CORS error, check the API log for a failed request
  and verify the frontend origin against `CORS_ORIGINS`.
