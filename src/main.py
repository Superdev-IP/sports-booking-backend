import asyncio
from contextlib import asynccontextmanager
import logging

from src.api import (
    auth,
    services,
    bookings,
    facilities,  # importă și alte routere (auth, bookings etc.)
)
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from src.core.config import settings

from src.services.waitlist import process_waitlists

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app):
    stopped = asyncio.Event()

    async def poll():
        while not stopped.is_set():
            try:
                await asyncio.wait_for(stopped.wait(), timeout=30)
            except TimeoutError:
                try:
                    await asyncio.to_thread(process_waitlists)
                except Exception:
                    logger.exception("Could not process booking waitlists")

    task = asyncio.create_task(poll())
    try:
        yield
    finally:
        stopped.set()
        await task


app = FastAPI(
    lifespan=lifespan,
    title="Campus Sports Booking API",
    description="API pentru platforma de management și rezervare a facilităților sportive universitare.",
    version="1.0.0",
    openapi_url="/openapi.json" if settings.enable_api_docs else None,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Booking-Conflict"],
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
}
API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        async def send_with_headers(message: Message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers.update(SECURITY_HEADERS)
                if not headers.get("content-type", "").startswith("text/html"):
                    headers["Content-Security-Policy"] = API_CSP
            await send(message)

        await self.app(scope, receive, send_with_headers)


app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(500)
async def internal_error(_request: Request, _exception: Exception):
    return PlainTextResponse("Internal Server Error", status_code=500, headers={
        **SECURITY_HEADERS,
        "Content-Security-Policy": API_CSP,
    })


app.include_router(facilities.router)
app.include_router(auth.router)
app.include_router(bookings.router)
app.include_router(services.router)


@app.get("/")
def read_root():
    return {"message": "Campus Sports Booking API is running."}
