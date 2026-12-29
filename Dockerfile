FROM python:3.12-slim AS build
WORKDIR /build
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
COPY requirements.txt ./
RUN /opt/venv/bin/pip install --no-cache-dir --require-hashes -r requirements.txt

FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PATH=/opt/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ENV DATABASE_URL=sqlite:///./data/d2c_agent.db TOOLS_MODE=mock PORT=8000
COPY --from=build /opt/venv /opt/venv
RUN useradd --uid 10001 --create-home app
COPY --chown=app:app . .
RUN mkdir -p /app/data && chown app:app /app/data
USER app

EXPOSE 8000

# Render sets RENDER_EXTERNAL_URL; it is the public address unless PUBLIC_APP_URL says otherwise.
CMD ["sh", "-c", "export PUBLIC_APP_URL=${PUBLIC_APP_URL:-$RENDER_EXTERNAL_URL}; exec uvicorn gateway.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips=${TRUSTED_PROXY_IPS:-127.0.0.1}"]
