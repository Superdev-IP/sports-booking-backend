# sports-booking-backend
Partea backend pentru aplicatia "Sports Booking"

```shell
uv run uvicorn src.main:app --reload
```

Set `DATABASE_URL`, `SECRET_KEY`, and `CORS_ORIGINS` in `.env`. Apply
`migrations/001_facility_details.sql` to an existing database before deploying the
facility description, usage conditions, and hourly price fields.

Apply `migrations/002_booking_rules.sql` after migration 001. Weekly hours use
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
Waitlist entries record interest in an occupied interval and require manual
follow-up.

Run `uv run pytest` for the backend tests. Set `TEST_DATABASE_URL` to a PostgreSQL
URL to also run the integration tests. These tests create and remove an isolated
schema.
