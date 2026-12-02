"""Campus Sports Booking tools for a local MCP client using stdio."""
import os
from datetime import date
from urllib.parse import urlsplit

import httpx
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from src.models.schemas import BookingCreate, WaitlistAccept

server = FastMCP("Campus Sports Booking")
READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


async def api(method: str, path: str, *, protected: bool = False, body=None):
    endpoint = os.getenv("CAMPUS_API_URL", "http://127.0.0.1:8000/api/v1").rstrip("/")
    token = os.getenv("CAMPUS_ACCESS_TOKEN")
    if protected and not token:
        raise ToolError("Set CAMPUS_ACCESS_TOKEN to your Campus Sports Booking access token.")
    url = urlsplit(endpoint)
    if protected and url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ToolError("Use HTTPS for authenticated requests to a remote Campus API.")
    headers = {"Authorization": f"Bearer {token}"} if protected else {}
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False) as client:
            response = await client.request(method, endpoint + path, headers=headers, json=body)
        data = response.json()
    except (httpx.RequestError, ValueError):
        raise ToolError("The Campus Sports Booking API could not be reached or returned an invalid response.") from None
    if not response.is_success:
        detail = data.get("detail") if isinstance(data, dict) else None
        raise ToolError(detail if isinstance(detail, str) else f"Campus API returned HTTP {response.status_code}.")
    return data


@server.tool(annotations=READ_ONLY)
async def list_facilities():
    """List public sports facilities and their statuses."""
    return await api("GET", "/facilities")


@server.tool(annotations=READ_ONLY)
async def weekly_availability(facility_id: int, week: date):
    """See a facility's opening hours and free or occupied blocks for a week."""
    return await api("GET", f"/facilities/{facility_id}/availability?week={week.isoformat()}")


@server.tool(annotations=READ_ONLY)
async def my_bookings():
    """List bookings belonging to the authenticated member."""
    return await api("GET", "/bookings", protected=True)


@server.tool(annotations=READ_ONLY)
async def quote_booking(booking: BookingCreate):
    """Preview a booking's price and priority warning."""
    return await api("POST", "/bookings/quote", protected=True, body=booking.model_dump(mode="json"))


@server.tool()
async def create_booking(booking: BookingCreate):
    """Confirm a booking after reviewing its quote and acknowledging any priority warning."""
    if booking.expectedQuote is None:
        raise ToolError("Include the quote reviewed by the member.")
    return await api("POST", "/bookings", protected=True, body=booking.model_dump(mode="json"))


@server.tool()
async def cancel_booking(booking_id: int):
    """Cancel a future booking belonging to the authenticated member."""
    return await api("POST", f"/bookings/{booking_id}/cancel", protected=True)


@server.tool(annotations=READ_ONLY)
async def my_waitlist():
    """List the authenticated member's waitlist requests and active offers."""
    return await api("GET", "/waitlist", protected=True)


@server.tool()
async def join_waitlist(booking: BookingCreate):
    """Join the waitlist for an occupied facility interval."""
    return await api("POST", "/waitlist", protected=True, body=booking.model_dump(mode="json"))


@server.tool()
async def withdraw_waitlist(booking_id: int):
    """Withdraw a waitlist request or decline its active offer."""
    return await api("POST", f"/waitlist/{booking_id}/withdraw", protected=True)


@server.tool(annotations=READ_ONLY)
async def quote_waitlist_offer(booking_id: int):
    """Preview the price and priority warning for an active waitlist offer."""
    return await api("GET", f"/waitlist/{booking_id}/quote", protected=True)


@server.tool()
async def accept_waitlist_offer(booking_id: int, acceptance: WaitlistAccept):
    """Confirm an active offer using the quote reviewed by the member."""
    return await api("POST", f"/waitlist/{booking_id}/accept", protected=True, body=acceptance.model_dump(mode="json"))


@server.tool(annotations=READ_ONLY)
async def list_subscription_plans():
    """List active public subscription plans."""
    return await api("GET", "/subscriptions")


@server.tool(annotations=READ_ONLY)
async def my_subscriptions():
    """List the authenticated member's subscriptions."""
    return await api("GET", "/subscriptions/mine", protected=True)


@server.tool()
async def subscribe(plan_id: int):
    """Activate a subscription after the member has reviewed the plan."""
    return await api("POST", f"/subscriptions/{plan_id}/subscribe", protected=True)


@server.tool()
async def cancel_subscription(membership_id: int):
    """End a subscription belonging to the authenticated member."""
    return await api("POST", f"/subscriptions/mine/{membership_id}/cancel", protected=True)


@server.tool(annotations=READ_ONLY)
async def my_notifications():
    """List the authenticated member's booking and membership notifications."""
    return await api("GET", "/notifications", protected=True)


if __name__ == "__main__":
    server.run(transport="stdio")
