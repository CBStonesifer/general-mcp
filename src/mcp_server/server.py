from fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import PlainTextResponse

from .settings import settings
from .tools import register_all


def build_server() -> FastMCP:
    auth = None
    if settings.auth_enabled:
        from fastmcp.server.auth.providers.workos import AuthKitProvider

        auth = AuthKitProvider(
            authkit_domain=settings.authkit_domain,
            base_url=settings.public_base_url,
        )

    mcp = FastMCP("MCP Server", auth=auth)
    register_all(mcp)

    @mcp.custom_route("/health", methods=["GET"])
    async def health(_: Request) -> PlainTextResponse:
        return PlainTextResponse("ok")

    return mcp


mcp = build_server()


def main() -> None:
    mcp.run(
        transport="http",
        host=settings.host,
        port=settings.port,
        path="/mcp",
        stateless_http=True,
    )


if __name__ == "__main__":
    main()
