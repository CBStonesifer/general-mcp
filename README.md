# Custom MCP Server

A boilerplate for building OAuth-secured remote MCP servers on **Google Cloud Run** with **WorkOS AuthKit**. Built with Python + [FastMCP](https://github.com/jlowin/fastmcp).

---

## What's included

- Stateless HTTP MCP server (required for Cloud Run's scale-to-zero)
- WorkOS AuthKit OAuth provider (toggle on/off via env var)
- `/health` endpoint for Cloud Run health checks
- Clean extensibility pattern: drop a module in `tools/` to add a new API
- GCP Secret Manager integration — no secrets baked into images

---

## Prerequisites

- Python 3.11+
- [`uv`](https://docs.astral.sh/uv/) installed
- A [WorkOS](https://workos.com) account (for auth)
- A GCP project with billing enabled (for deploy)
- `gcloud` CLI authenticated

---

## Local development

```bash
uv sync --extra dev
cp .env.example .env        # edit as needed
uv run python -m mcp_server.server
```

```bash
# Health check
curl localhost:8080/health

# Inspect tools interactively
npx @modelcontextprotocol/inspector   # connect to http://localhost:8080/mcp
```

Leave `AUTHKIT_DOMAIN` empty in `.env` to run without OAuth — useful for local development and testing.

```bash
# Run tests
uv run pytest
```

---

## Adding a new API

1. **Client** — `src/mcp_server/clients/<api>.py`
   - Thin `httpx.AsyncClient` wrapper
   - Custom `*Error` exception class
   - Accept an optional `transport` parameter for testability

2. **Tools** — `src/mcp_server/tools/<api>.py`
   - `def register(mcp: FastMCP) -> None` with `@mcp.tool` decorated functions

3. **Wire it up** — add `<api>.register(mcp)` to `register_all` in `src/mcp_server/tools/__init__.py`

4. **Config** — add any required env vars to `src/mcp_server/settings.py` and `.env.example`

5. **Deploy** — pass secrets via `--set-secrets` (see below)

---

## WorkOS AuthKit setup (one-time)

1. Create a [WorkOS](https://workos.com) account and enable AuthKit.
2. Note your **AuthKit domain** (e.g. `https://your-app.authkit.app`).
3. Enable **Dynamic Client Registration** in the AuthKit dashboard.
4. Add your SSO connection and restrict sign-in to your email domain(s).

---

## Deploy to Cloud Run

```bash
PROJECT=your-gcp-project
REGION=us-central1
SERVICE=custom-mcp

gcloud config set project "$PROJECT"

# Enable required services
gcloud services enable run.googleapis.com secretmanager.googleapis.com cloudbuild.googleapis.com
```

### First deploy

```bash
# 1. Store any API secrets in Secret Manager
printf '%s' "$MY_API_KEY" | gcloud secrets create my-api-key --data-file=-

# 2. Deploy (Cloud Build builds the image from source)
gcloud run deploy "$SERVICE" \
  --source . \
  --region "$REGION" \
  --allow-unauthenticated \
  --set-secrets MY_API_KEY=my-api-key:latest \
  --set-env-vars AUTHKIT_DOMAIN=https://your-app.authkit.app
```

### Grant secret access to the runtime service account

```bash
SA=$(gcloud run services describe "$SERVICE" --region "$REGION" \
  --format='value(spec.template.spec.serviceAccountName)')

gcloud secrets add-iam-policy-binding my-api-key \
  --member="serviceAccount:$SA" \
  --role=roles/secretmanager.secretAccessor
```

### Set PUBLIC_BASE_URL and redeploy

The Cloud Run URL isn't known until after the first deploy. Capture it and update:

```bash
URL=$(gcloud run services describe "$SERVICE" --region "$REGION" \
  --format='value(status.url)')

gcloud run services update "$SERVICE" --region "$REGION" \
  --set-env-vars AUTHKIT_DOMAIN=https://your-app.authkit.app,PUBLIC_BASE_URL=$URL

echo "MCP endpoint: $URL/mcp"
```

---

## Connect to Claude

Claude.ai → **Settings** → **Connectors** → **Add custom connector** → enter `https://<your-cloud-run-url>/mcp` → complete the WorkOS SSO login.

---

## Environment variables

| Variable | Required | Default | Description |
|---|---|---|---|
| `AUTHKIT_DOMAIN` | No | `""` | WorkOS AuthKit domain. Leave empty for no auth. |
| `PUBLIC_BASE_URL` | Yes (prod) | `http://localhost:8080` | Public URL for OAuth metadata. |
| `HOST` | No | `0.0.0.0` | Bind address. |
| `PORT` | No | `8080` | Bind port. |

Add API-specific variables to `settings.py` as you extend the server.

---

## Project structure

```
src/mcp_server/
├── server.py          # FastMCP setup, auth, /health route
├── settings.py        # All env vars (pydantic-settings)
├── __main__.py        # Entry point
├── clients/           # HTTP wrappers for external APIs
│   └── __init__.py
└── tools/             # MCP tool registrations
    └── __init__.py    # register_all() wires tools into the server
tests/
Dockerfile
pyproject.toml
```
