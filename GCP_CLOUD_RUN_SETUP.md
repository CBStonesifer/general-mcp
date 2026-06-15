# GCP Cloud Run Setup — Braemont MCP

## Overview

**braemont-mcp** is an OAuth-secured remote MCP server that exposes Airtable to Claude (and other MCP clients) over HTTP. It runs on **Google Cloud Run** using **FastMCP** (Python), with **WorkOS AuthKit** handling OAuth/SSO. No IaC, no EC2, no load balancers — just `gcloud run deploy`.

---

## Stack

| Layer | Choice |
|---|---|
| Language / runtime | Python 3.13 + `uv` |
| MCP framework | `fastmcp >= 2.12` |
| HTTP client | `httpx` (async) |
| Config | `pydantic-settings` (reads `.env` + env vars) |
| Auth | WorkOS AuthKit (`AuthKitProvider` built into FastMCP) |
| Hosting | Google Cloud Run (serverless containers) |
| Secrets | GCP Secret Manager (injected at runtime) |
| Container build | Cloud Build (via `--source .`) |

---

## Project Structure

```
braemont-mcp/
├── src/braemont_mcp/
│   ├── server.py          # FastMCP app factory + /health route
│   ├── settings.py        # pydantic-settings, single source of truth for env config
│   ├── __main__.py        # entrypoint
│   ├── clients/
│   │   └── airtable.py    # thin async httpx wrapper around Airtable REST API
│   └── tools/
│       ├── __init__.py    # register_all() — wires tools into the MCP server
│       └── airtable.py    # @mcp.tool definitions (list, get, create, update, delete)
├── tests/
│   └── test_airtable_client.py   # unit tests via httpx.MockTransport
├── Dockerfile
├── pyproject.toml
├── uv.lock
└── .env.example
```

---

## What Was Built

### 1. Airtable Client (`src/braemont_mcp/clients/airtable.py`)

A minimal async `httpx` wrapper. One `_request` helper manages auth headers, error propagation, and timeout. Public methods:

- `list_bases()` — meta API, all accessible bases
- `list_tables(base_id)` — schema for a base
- `list_records(base_id, table, ...)` — supports `fields`, `filterByFormula`, `view`, `maxRecords`
- `get_record(base_id, table, record_id)`
- `create_records(base_id, table, records)` — batch
- `update_records(base_id, table, records)` — batch PATCH
- `delete_records(base_id, table, record_ids)` — batch DELETE

The client accepts an optional `httpx.AsyncBaseTransport` so tests can inject `MockTransport` without hitting the network.

### 2. MCP Tools (`src/braemont_mcp/tools/airtable.py`)

Seven `@mcp.tool` functions registered via `register(mcp)`. Each is a thin async shim over the client. `register_all()` in `tools/__init__.py` calls `airtable.register(mcp)` — the extension point for future APIs.

### 3. Server (`src/braemont_mcp/server.py`)

`build_server()` factory:
- Conditionally wires `AuthKitProvider` when `AUTHKIT_DOMAIN` is set (auth is off locally if the var is empty)
- Registers all tools
- Adds a `GET /health` route (required by Cloud Run health checks)

Runs via `mcp.run(transport="http", path="/mcp", stateless_http=True)` — stateless so Cloud Run can scale to zero and spin up fresh instances per request.

### 4. Settings (`src/braemont_mcp/settings.py`)

Single `pydantic-settings` `Settings` class. All env vars in one place:

| Var | Default | Purpose |
|---|---|---|
| `AIRTABLE_PAT` | `""` | Airtable personal access token |
| `AUTHKIT_DOMAIN` | `""` | WorkOS AuthKit domain (empty = no auth) |
| `PUBLIC_BASE_URL` | `http://localhost:8080` | Included in OAuth metadata |
| `HOST` | `0.0.0.0` | Bind address |
| `PORT` | `8080` | Bind port |

`auth_enabled` is a computed property — `bool(authkit_domain)`.

### 5. Dockerfile

```dockerfile
FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src ./src
RUN uv sync --no-dev --frozen
ENV PORT=8080
CMD ["uv", "run", "python", "-m", "braemont_mcp.server"]
```

Copies `uv` from its official image to keep the layer small. `--frozen` ensures the lockfile is authoritative.

### 6. Tests (`tests/test_airtable_client.py`)

Three async pytest tests (no mocks, uses `httpx.MockTransport`):
- `test_list_bases_returns_bases` — verifies auth header and response parsing
- `test_error_status_raises` — 4xx/5xx → `AirtableError`
- `test_missing_pat_raises_on_request` — empty PAT raises before making a network call

---

## Local Development

```bash
uv sync --extra dev
cp .env.example .env        # set AIRTABLE_PAT; leave AUTHKIT_DOMAIN empty
uv run python -m braemont_mcp.server

# verify
curl localhost:8080/health
npx @modelcontextprotocol/inspector   # → connect to http://localhost:8080/mcp

uv run pytest
```

---

## Deploy to Cloud Run

```bash
PROJECT=your-gcp-project
REGION=us-central1

gcloud config set project "$PROJECT"
gcloud services enable run.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com

# Store Airtable PAT as a secret
printf '%s' "$AIRTABLE_PAT" | gcloud secrets create airtable-pat --data-file=-

# First deploy — Cloud Build builds the image from source
gcloud run deploy braemont-mcp \
  --source . \
  --region "$REGION" \
  --allow-unauthenticated \
  --set-secrets AIRTABLE_PAT=airtable-pat:latest \
  --set-env-vars AUTHKIT_DOMAIN=https://your-app.authkit.app

# Grant the runtime service account access to the secret
SA=$(gcloud run services describe braemont-mcp \
  --region "$REGION" \
  --format='value(spec.template.spec.serviceAccountName)')
gcloud secrets add-iam-policy-binding airtable-pat \
  --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretAccessor

# Capture the assigned URL, set PUBLIC_BASE_URL, redeploy
URL=$(gcloud run services describe braemont-mcp \
  --region "$REGION" \
  --format='value(status.url)')
gcloud run services update braemont-mcp \
  --region "$REGION" \
  --set-env-vars AUTHKIT_DOMAIN=https://your-app.authkit.app,PUBLIC_BASE_URL=$URL

echo "MCP endpoint: $URL/mcp"
```

### Why this approach

- `--source .` triggers Cloud Build — no local Docker required, no registry to manage
- Secrets come from GCP Secret Manager (never in env vars at rest, never in source)
- `PUBLIC_BASE_URL` is set after the first deploy because Cloud Run assigns the URL on first run
- `--allow-unauthenticated` is safe here because WorkOS AuthKit enforces auth at the app layer on `/mcp`

---

## WorkOS AuthKit (one-time setup)

1. Create a WorkOS account and enable AuthKit — note the AuthKit domain (e.g. `https://your-app.authkit.app`)
2. Enable **Dynamic Client Registration** (required for MCP clients to self-register)
3. Add your enterprise SSO connection and restrict sign-in to your org's email domain(s)

---

## Connect in Claude

Claude.ai → **Settings** → **Connectors** → **Add custom connector** → enter `https://<url>/mcp` → complete the WorkOS/SSO login flow.

---

## Extensibility Pattern

To add a new API (e.g. Notion, Linear):

1. `src/braemont_mcp/clients/<api>.py` — async `httpx` wrapper
2. `src/braemont_mcp/tools/<api>.py` — `def register(mcp): ...` with `@mcp.tool` functions
3. `tools/__init__.py` — add `<api>.register(mcp)` to `register_all`
4. On deploy — add `--set-secrets <ENV_VAR>=<secret-name>:latest`

Auth, transport, Docker, and Cloud Run config are unchanged.
