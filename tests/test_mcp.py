import asyncio

import httpx
import pytest

from src import mcp_server


def test_tools_register_and_require_member_token(monkeypatch):
    monkeypatch.delenv("CAMPUS_ACCESS_TOKEN", raising=False)
    tools = {tool.name for tool in asyncio.run(mcp_server.server.list_tools())}
    assert {"weekly_availability", "cancel_booking", "accept_waitlist_offer", "my_subscriptions"} <= tools
    with pytest.raises(mcp_server.ToolError, match="CAMPUS_ACCESS_TOKEN"):
        asyncio.run(mcp_server.my_bookings())


def test_mcp_forwards_member_token_and_rest_error(monkeypatch):
    monkeypatch.setenv("CAMPUS_ACCESS_TOKEN", "test-member-token")
    monkeypatch.setenv("CAMPUS_API_URL", "http://127.0.0.1:8000/api/v1")
    client = httpx.AsyncClient

    def handle(request):
        assert request.headers["Authorization"] == "Bearer test-member-token"
        assert request.url.path == "/api/v1/bookings/123/cancel"
        assert request.method == "POST"
        return httpx.Response(404, json={"detail": "Rezervarea nu există."})

    monkeypatch.setattr(mcp_server.httpx, "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(handle), **kwargs))
    with pytest.raises(mcp_server.ToolError, match="Rezervarea nu există"):
        asyncio.run(mcp_server.cancel_booking(123))


def test_stdio_client_negotiates_and_lists_tools():
    import sys

    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    async def connect():
        parameters = StdioServerParameters(command=sys.executable, args=["-m", "src.mcp_server"])
        async with stdio_client(parameters) as (read, write):
            async with ClientSession(read, write) as session:
                await session.initialize()
                tools = await session.list_tools()
                assert "my_notifications" in {tool.name for tool in tools.tools}

    asyncio.run(asyncio.wait_for(connect(), timeout=10))
