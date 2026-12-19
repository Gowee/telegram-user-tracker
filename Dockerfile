FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

RUN groupadd -r tut && useradd -r -g tut tut
WORKDIR /app
VOLUME ["/app/session"]

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH"

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev --no-editable && \
    chown -R tut:tut /app

USER tut
RUN chmod +x entrypoint.sh
ENTRYPOINT ["/app/entrypoint.sh"]
