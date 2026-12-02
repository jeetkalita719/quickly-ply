# The bot in one process. The browser runs at the cloud provider, so the image needs no browser of its own:
# Playwright only connects to it over CDP.
FROM ghcr.io/astral-sh/uv:0.11.28-python3.12-trixie-slim

# Playwright's bundled Node driver needs libatomic, which the slim image leaves out.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 PYTHONUNBUFFERED=1

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-install-project
COPY src ./src
RUN uv sync --locked

ENV DATA_DIR=/data
CMD ["uv", "run", "--no-sync", "python", "-m", "quickly_ply"]
