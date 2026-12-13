FROM node:24-bookworm-slim AS ui
WORKDIR /opt/ficuspulse/apps/web
RUN npm install -g pnpm@11.25.0
COPY apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY apps/web/ ./
COPY packages/rum/ ../../packages/rum/
RUN pnpm build

FROM python:3.13-slim-bookworm
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
COPY requirements.lock ./
# Playwright needs libatomic to start its bundled Node.js before installing Chromium.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && pip install --no-cache-dir -r requirements.lock \
    && python -m playwright install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 ficuspulse
COPY apps/ ./apps/
COPY packages/ ./packages/
COPY deploy/ ./deploy/
COPY alembic.ini ./
COPY --from=ui /opt/ficuspulse/apps/web/dist ./apps/web/dist
USER ficuspulse
CMD ["python", "-m", "uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
