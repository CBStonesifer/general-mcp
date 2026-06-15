# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
uv sync --extra dev                                                    # install all deps including dev
uv run python -m mcp_server.server                                    # run server (binds to localhost:8080)
uv run pytest                                                          # all tests
uv run pytest tests/test_<client>.py::test_<case>                    # single test
```

Health check: `curl localhost:8080/health`
Inspect tools interactively: `npx @modelcontextprotocol/inspector` → connect to `http://localhost:8080/mcp`

## Architecture

The server is a **stateless HTTP MCP server** built on FastMCP. `stateless_http=True` is required for Cloud Run (no sticky sessions, scales to zero).

**Startup flow:** `build_server()` in `server.py` reads `settings.py`, conditionally constructs an `AuthKitProvider` (WorkOS OAuth), calls `tools.register_all(mcp)`, and adds a `/health` route. Auth is off when `AUTHKIT_DOMAIN` is empty — this is the local dev mode.

**Extensibility pattern — adding a new API:**
1. `src/mcp_server/clients/<api>.py` — async `httpx` wrapper with a custom `*Error` exception
2. `src/mcp_server/tools/<api>.py` — `def register(mcp: FastMCP) -> None` with `@mcp.tool` functions
3. `tools/__init__.py` — add `<api>.register(mcp)` to `register_all`
4. `settings.py` — add any required env vars
5. On deploy — `--set-secrets <ENV_VAR>=<secret-name>:latest`

**Config:** All env vars live exclusively in `settings.py` (`pydantic-settings`). Do not read env vars anywhere else.

**Testing:** Tests use `httpx.MockTransport` injected via the client constructor — no patching/monkeypatching. Keep this pattern for new client tests.

## Deployment

Cloud Run via `gcloud run deploy custom-mcp --source .` (Cloud Build builds the image). Secrets come from GCP Secret Manager, never baked into env vars at rest. `PUBLIC_BASE_URL` must be set to the Cloud Run URL after the first deploy (the URL isn't known until then). See `README.md` for the full deploy sequence.
