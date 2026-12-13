<div align="center">
  <img src="apps/web/public/mark.svg" width="56" alt="">
  <h1>FicusPulse</h1>
  <p>Self-hosted website uptime and page performance monitoring.</p>
  <p><a href="docs/RU.md">Инструкция на русском</a> · <a href="docs/operations.md">Operations</a> · <a href="docs/mobile.png">Mobile view</a></p>
</div>

![FicusPulse overview with synthetic demo data](docs/overview.png)

A server can return HTTP 200 in 180 ms while a customer waits six seconds for a product card. FicusPulse measures both, then shows whether real mobile visitors experience the same delay. It runs on one machine with an optional fleet of regional agents.

**Version 0.1.0 · local preview.** One administrator. No hosted account required. The demo uses fictional measurements in a separate database. The UI is in English.

## Try it locally

Use Python 3.13, Node.js 24 and pnpm 11.25.0. Run commands from the repository root.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
(cd apps/web && pnpm install --frozen-lockfile && pnpm build)
python manage.py demo
```

Open [the demo](http://127.0.0.1:8411). Choose **Pages → /products/:id → /products/42**. Switch between LCP and INP. Try **Dashboards → Edit layout** to move or resize widgets. The demo discards layout changes on refresh. Stop it with Ctrl+C.

### Start monitoring

```sh
python manage.py init
python -m playwright install chromium
python manage.py run
```

Open [the workspace](http://127.0.0.1:8410). Copy the setup key from your local `.env` and set a password of 12 or more characters. The setup key is used only when creating the owner. Select **Add monitor**, enter an authorized page URL, confirm it and wait for the first check. The dashboard refreshes every 15 seconds.

The local runner uses SQLite unless `DATABASE_URL` is set. Use PostgreSQL for persistent installations. On macOS, after building the project, double-click `FicusPulse.command` to launch the workspace and open the browser. The launcher can use an installed Google Chrome.

### Docker Compose

```sh
python3 manage.py init
docker compose up --build -d
docker compose logs -f api worker
```

Run `init` once. Skip it if you already have a generated `.env`. Compose starts PostgreSQL 17, runs migrations, then starts the API with the built React app and one scheduler/worker. The API binds to localhost on port 8410. Docker Compose has not been runtime-tested on the development Mac. See [operations](docs/operations.md) for deployment boundaries, upgrades, backups and remote agents.

## Explore the data

| View | What it answers |
|---|---|
| Overview | Which monitors are failing? How much of the period was observed? How did the median and p95 change? |
| Monitors | Did DNS, connection setup, TLS, response headers or a visible page element become slow? |
| Pages | Which group or public URL changed? Is its real-user p75 different on mobile and desktop? |
| Incidents | Which rule fired, when did it fire, and when was recovery confirmed? |
| Agents | Which remote points are reporting? Select a region in Overview to inspect its data. |
| Dashboards | Build several layouts with response time, comparison, uptime, regional map, incident, heatmap and slow-page widgets. |
| Notifications | See per-channel delivery outcomes and retry failed deliveries. |

![A fictional product group, split by device](docs/rum.png)

## How checks work

1. The scheduler snapshots monitor settings and creates a job per assigned point. The local worker and optional agents report one result per job. Browser checks use fresh Chromium contexts.
2. The server combines results under the monitor's any, majority, all or custom-count rule. A missing result is unknown. A timeout returned by a working agent counts as a failed check.
3. Uptime is successful time divided by time with a known verdict. Coverage is time with a known verdict divided by eligible time. A slow successful HTTP response still counts as available. An open incident does not extend measured downtime while recovery is being confirmed.
4. The detector compares each interval's median response against recent history. A run of slow observations opens a latency incident. The default recovery requires three consecutive healthy observations. Each monitor can override the count.
5. The incident and the delivery records commit together. Separate workers retry Telegram, email and webhooks. Delivery is at least once under retries. Webhook consumers should deduplicate by `event_id`.

## Development

- `apps/web` contains React, TypeScript, ECharts, the grid editor and the RUM build script.
- `apps/api` contains FastAPI and metric queries. The local API schema is available at [the running API](http://127.0.0.1:8410/docs).
- `apps/worker` contains scheduling, sitemap ingestion, incident processing and delivery.
- `apps/agent` contains HTTP and browser checks, shared by local and remote execution.
- `packages/core` contains models and calculation rules. `packages/rum` contains the visitor script.
- `deploy/migrations` contains Alembic migrations. `tests` contains the rule suite and the full browser smoke test.

```sh
RUN_BROWSER_TESTS=1 python -m pytest -q
ruff check apps packages tests manage.py
(cd apps/web && pnpm build)
```

For the end-to-end test, use a **new disposable database**. The test starts an API and a test site on localhost ports 18410 and 18412. It creates a test administrator, runs the local worker and a second agent, tests real Chromium metrics, and restarts the server to verify persistence.

```sh
export DATABASE_URL="sqlite:///$(mktemp -d)/smoke.db"
alembic upgrade head
python tests/smoke.py
```

The CI workflow also runs the smoke test against PostgreSQL. All source and screenshots in this checkout are local. Choose a distribution license before publishing.
