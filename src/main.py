from src.api import (
    auth,
    bookings,
    facilities,  # importă și alte routere (auth, bookings etc.)
)
from fastapi import FastAPI

app = FastAPI(
    title="Campus Sports Booking API",
    description="API pentru platforma de management și rezervare a facilităților sportive universitare.",
    version="1.0.0",
)

app.include_router(facilities.router)
app.include_router(auth.router)
app.include_router(bookings.router)


@app.get("/")
def read_root():
    return {"message": "Campus Sports Booking API is running."}
