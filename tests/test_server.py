import httpx
import pytest
from fastmcp import FastMCP

from mcp_server.server import build_server


def test_server_builds() -> None:
    mcp = build_server()
    assert isinstance(mcp, FastMCP)


async def test_health_endpoint() -> None:
    mcp = build_server()
    transport = httpx.ASGITransport(app=mcp.http_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/health")
    assert response.status_code == 200
    assert response.text == "ok"
