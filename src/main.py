from src.api import (
    auth,
    services,
    bookings,
    facilities,  # importă și alte routere (auth, bookings etc.)
)
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.core.config import settings

app = FastAPI(
    title="Campus Sports Booking API",
    description="API pentru platforma de management și rezervare a facilităților sportive universitare.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Booking-Conflict"],
)

app.include_router(facilities.router)
app.include_router(auth.router)
app.include_router(bookings.router)
app.include_router(services.router)


@app.get("/")
def read_root():
    return {"message": "Campus Sports Booking API is running."}
