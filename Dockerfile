FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_CACHE=1 \
    HF_HOME=/app/.cache/huggingface

# Run as a normal user, not root. Created first so every later layer is
# already owned by app; a chown at the end would copy the whole model cache
# into a new layer and nearly double the image size.
RUN useradd --create-home app && chown app /app
USER app

# 1. Dependencies only: this layer is cached until uv.lock changes
COPY --chown=app pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# 2. Bake the open models in, so the container never downloads at runtime
RUN uv run --no-sync python -c "from sentence_transformers import SentenceTransformer, CrossEncoder; SentenceTransformer('BAAI/bge-small-en-v1.5'); CrossEncoder('BAAI/bge-reranker-base')"

# 3. Project code (changes often, so it comes last)
COPY --chown=app README.md ./
COPY --chown=app src ./src
RUN uv sync --locked --no-dev

ENV HF_HUB_OFFLINE=1 PATH="/app/.venv/bin:$PATH"

EXPOSE 8000
CMD ["uvicorn", "autospec.api:app", "--host", "0.0.0.0", "--port", "8000"]
