# sports-booking-backend
Partea backend pentru aplicatia "Sports Booking"

```shell
uv run uvicorn src.main:app --reload
```

Set `DATABASE_URL`, `SECRET_KEY`, and `CORS_ORIGINS` in `.env`. Apply
`migrations/001_facility_details.sql` to an existing database before deploying the
facility description, usage conditions, and hourly price fields.
