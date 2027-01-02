FROM ghcr.io/astral-sh/uv:python3.15-trixie-slim@sha256:864fec3566dc96fed76c6cc5aeb3b7d4f508f857b9ab976f418afcc502baafcf
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_NO_DEV=1 FLYWHEEL_SCENARIOS=/data
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project
COPY README.md LICENSE ./
COPY flywheel flywheel
RUN uv sync --frozen && chmod -R a+rX /app && useradd -u 1000 flywheel && mkdir /data && chown flywheel /data
USER flywheel
ARG FLYWHEEL_VERSION=dev
ENV FLYWHEEL_VERSION=$FLYWHEEL_VERSION
VOLUME /data
EXPOSE 8765
# No login in the app: publish only to localhost, e.g. docker run -p 127.0.0.1:8765:8765 -v flywheel:/data IMAGE
CMD ["/app/.venv/bin/flywheel", "--host", "0.0.0.0", "--no-browser"]
