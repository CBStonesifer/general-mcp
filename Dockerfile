FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src ./src

RUN uv sync --no-dev --frozen

ENV PORT=8080
CMD ["uv", "run", "python", "-m", "mcp_server.server"]
