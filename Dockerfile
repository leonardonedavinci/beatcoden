FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.10.10 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY docs/__init__.py docs/openapi.yaml ./docs/
COPY src ./src

# /data holds only the track counter (ADR 0004). A new named volume copies this owner.
RUN uv sync --locked --no-dev --no-editable --no-cache && \
    useradd --create-home --shell /usr/sbin/nologin appuser && \
    mkdir /data && chown appuser:appuser /data

ENV HOME=/home/appuser
USER appuser
RUN python -m codemusic --warmup-grammars

EXPOSE 8000

CMD ["uvicorn", "codemusic.api.app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
