FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.18 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
COPY src ./src
COPY scripts ./scripts
RUN uv sync --locked --no-dev --no-editable
ENV PATH="/app/.venv/bin:$PATH" SWING_DATA_DIR=/app/data
CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
