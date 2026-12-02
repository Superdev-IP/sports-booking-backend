# sports-booking-backend
Partea backend pentru aplicatia "Sports Booking"

### Database setup

For a fresh install, create an empty database using your PostgreSQL connection
settings, then load the complete application schema.

```shell
createdb --encoding=UTF8 sports
psql --dbname=sports --set=ON_ERROR_STOP=1 --file=migrations/bootstrap.sql
```

The bootstrap includes the schema through migration 003. For an existing
installation, apply any pending numbered migrations in order, starting with
`001_facility_details.sql`, then `002_booking_rules.sql` and
`003_member_workflows.sql`.

Set `DATABASE_URL`, `SECRET_KEY`, and `CORS_ORIGINS` in `.env` using
`.env.example` as a reference, then start the API.

```shell
uv run uvicorn src.main:app --reload
```

Weekly hours use
Europe/Bucharest and weekdays run from Monday (0) through Sunday (6). Existing
facilities without configured hours are open all day when marked available.
Naive reservation timestamps are interpreted as UTC.

Administrators can set opening hours and the booking type priority order per
facility. Priority requires acknowledgment from lower-ranked applicants and
confirmed reservations keep their intervals. Students and external users can
request external bookings, teachers can also request teaching bookings, and
administrators can request all categories. Group leaders have read-only access
to availability.

Set `STUDENT_DISCOUNT_PERCENT` to the approved percentage for the facility
charge. It defaults to zero. Hourly rates are prorated by duration. Admins can
add equipment and create or update subscription plans through the API.

Run `uv run pytest` for the backend tests. Set `TEST_DATABASE_URL` to a PostgreSQL
URL to also run the integration tests. These tests create and remove an isolated
schema.

Members can cancel future bookings until `CANCELLATION_NOTICE_MINUTES` before the start.
Administrators can cancel future bookings. Confirmations, cancellations,
facility schedule changes that affect existing reservations, and waitlist
offers appear in the member's in-app inbox.

Available slots are offered in the facility's configured booking-type
priority order, then by queue order. An offer holds the facility for
`WAITLIST_OFFER_MINUTES` or until the slot starts, whichever comes first.
Declined or expired offers release the interval to the next member. Waitlist
offers cover the facility, with a fresh quote at acceptance. The API checks
queues every 30 seconds and when members open their bookings or notifications.

Subscription plans have a duration and a facility discount. Activating a plan
records its price and terms and starts the membership immediately. Members
can cancel or re-enroll. A booking wholly inside an active membership receives
the highest applicable facility discount. When both student and subscription
discounts apply, the larger one is used. Payment collection is outside this workflow.

### MCP tools

Run the API and configure your MCP client to start `uv run python -m src.mcp_server` in the backend directory using stdio. Set `CAMPUS_API_URL`
if the API is hosted elsewhere. The default is
`http://127.0.0.1:8000/api/v1`. Public calendar, facility and subscription
catalog tools are available directly. For member tools, provide the
`accessToken` from `POST /api/v1/auth/login` as `CAMPUS_ACCESS_TOKEN` in the
client process environment. Protected calls use that member's REST
permissions. Restart the MCP process with a fresh token after expiry.
