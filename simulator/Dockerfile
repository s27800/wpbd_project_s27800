# Kontekst budowania to katalog główny repo, bo tam są uv.lock i data/.
FROM python:3.11-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-cache --only-group simulator

FROM python:3.11-slim-bookworm
WORKDIR /app
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN useradd --system --no-create-home simulator
COPY --from=build /app/.venv .venv
COPY data/ data/
COPY simulator/ simulator/
USER simulator
CMD ["python", "-m", "simulator.main"]
