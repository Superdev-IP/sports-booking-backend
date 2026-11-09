from fastapi import FastAPI
from app.api import facilities # importă și alte routere (auth, bookings etc.)
from app.api import facilities, auth
from app.api import facilities, auth, bookings


app = FastAPI(
    title="Campus Sports Booking API",
    description="API pentru platforma de management și rezervare a facilităților sportive universitare.",
    version="1.0.0"
)

app.include_router(facilities.router)
app.include_router(auth.router)
app.include_router(bookings.router)
@app.get("/")
def read_root():
    return {"message": "Campus Sports Booking API is running."}