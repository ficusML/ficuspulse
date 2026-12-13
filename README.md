<div align="center">
  <img src="apps/web/public/mark.svg" width="64" height="64" alt="">
  <h1>FicusPulse</h1>
  <p><strong>Self-hosted uptime monitoring and page performance analytics</strong></p>
  <p>Run scheduled checks, compare regions and see what real visitors experience on each page.</p>
  <p>
    <a href="#quick-start">Quick start</a> ·
    <a href="#try-the-demo">Local demo</a> ·
    <a href="docs/screenshots/README.md">Screenshots</a> ·
    <a href="docs/operations.md">Operations</a> ·
    <a href="docs/RU.md">На русском</a>
  </p>
  <p><strong>v0.1.0</strong> &nbsp; · &nbsp; React + TypeScript &nbsp; · &nbsp; Python + FastAPI &nbsp; · &nbsp; <a href="LICENSE">MIT</a></p>
</div>

[![FicusPulse overview showing median and p95 response times, uptime, coverage and six page monitors](docs/screenshots/overview.png)](docs/screenshots/overview.png)

In the demo store, all six monitors are up. Yet one product takes **5.1 seconds** to display its largest element for mobile visitors at the 75th percentile. The other products take about **1.8 seconds**. Open the [visitor breakdown](docs/screenshots/visitors.png) to see how a single slow page can hide inside a healthy site.

## What you can monitor

| Question | Where to look |
| --- | --- |
| Is checkout available? | **Monitors** runs HTTP checks or opens Chromium and waits for a visible element, such as a checkout button. Inspect DNS, TCP, TLS and response header timings for HTTP checks. |
| Which pages are slow? | **Pages** compares real-user LCP, INP and CLS by device, route group and individual public path. Add paths manually or review suggestions from sitemaps and the visitor script. |
| Is the problem regional? | **Agents** adds optional remote check locations. Choose how many locations must fail before each monitor is down. Filter the overview by region. |
| What changed this week? | **Dashboards** lets you drag and resize charts, compare pages, inspect hourly heatmaps and rank slow pages by mobile or desktop LCP. |
| When should I get an alert? | **Incidents** tracks outages and confirmed latency anomalies. Configure thresholds, baseline detection and recovery streaks. Receive updates in the app, by Telegram, email or webhook. |

| [Custom dashboard](docs/screenshots/dashboard.png) | [Checkout monitor](docs/screenshots/monitor.png) |
| :---: | :---: |
| [![Weekly heatmap, latency and slow pages](docs/screenshots/dashboard.png)](docs/screenshots/dashboard.png) | [![Checkout response times and recent checks by agent](docs/screenshots/monitor.png)](docs/screenshots/monitor.png) |

[View all seven screenshots](docs/screenshots/README.md) · [Regional agents](docs/screenshots/agents.png) · [Incident history](docs/screenshots/incidents.png) · [Mobile overview](docs/screenshots/mobile.png)

## Quick start

For a persistent installation, use **Docker Compose v2** and **Python 3**. Run these commands from the repository root. Skip the first command if you already have a generated `.env`.

```sh
python3 manage.py init
docker compose up --build -d
docker compose ps
```

Compose starts PostgreSQL 17, runs migrations and launches the API and worker. The API serves the bundled React app on the loopback interface.

1. Open [FicusPulse on port 8410](http://127.0.0.1:8410). Copy the value of `FICUSPULSE_SETUP_KEY` from your local `.env` and set an owner password of at least 12 characters.
2. Select **Add monitor** and enter a page you control. Choose **HTTP** for response headers or **Browser** for a visible CSS selector. Confirm the URL and click **Start monitoring**.
3. Open the monitor to inspect the first check. The dashboard refreshes every 15 seconds. Configure external channels under **Settings**.

Use `docker compose logs -f api worker` to watch startup. Run `docker compose down` to stop the stack and keep its database volume.

> **Deployment scope**
>
> This early release supports one owner and one scheduler. Keep the admin interface on a trusted network. Read the [operations guide](docs/operations.md) before exposing visitor endpoints, deploying remote agents or upgrading a database.

## Try the demo

Use **Python 3.13**, **Node.js 24** and **pnpm 11.25.0**. The demo creates a separate SQLite database with fictional measurements. It needs no external accounts or running PostgreSQL server.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
(cd apps/web && pnpm install --frozen-lockfile && pnpm build)
python manage.py demo
```

Open [the demo on port 8411](http://127.0.0.1:8411). Go to **Pages**, select `/products/:id`, then choose `/products/42`. Compare mobile and desktop LCP. In **Dashboards → Edit layout**, add a heatmap and switch to **Last 7 days**. Reload to reset the demo layout. Press Ctrl+C to stop the server.

<details>
<summary><strong>Run your own workspace from source</strong></summary>

Keep the virtual environment active and the web build from the steps above. Generate `.env` only once. Install Chromium for browser checks.

```sh
python manage.py init
python -m playwright install chromium
python manage.py run
```

Follow the [first sign-in steps](#quick-start) on port 8410. The runner starts the API and a worker, using `ficuspulse.db` unless you set `DATABASE_URL`. On macOS, you can reopen the built workspace with [FicusPulse.command](FicusPulse.command).

</details>

## Reading the numbers

**Uptime** measures the share of observed time when a monitor met its availability rule. **Coverage** measures the share of eligible time for which the system could reach a verdict.

For example, in a 60-minute window, suppose five minutes have no verdict and two minutes are down. Coverage is **55 / 60 = 91.67%**. Uptime is **53 / 55 = 96.36%**. If the entire window is unknown, coverage is zero and uptime is undefined.

- Each monitor can require any, a majority, all or a fixed number of locations to fail. Missing observations produce an unknown verdict when they could change the outcome.
- Latency alerts can use a fixed threshold or a rolling baseline. A slow successful response still counts as available. Recovery requires three consecutive healthy intervals by default.
- Real-user monitoring is opt-in. Approve a public route to see individual paths, or use a private template like `/account/:id` to aggregate without sending the actual ID. Discovery alone never starts a scheduled check.

## Architecture

The [React client](apps/web) renders ECharts and talks to [FastAPI](apps/api). The [worker](apps/worker) schedules checks, evaluates incidents and delivers notifications. [Agents](apps/agent) pull assignments from the API. Only the server and worker need database access. The optional [visitor script](packages/rum) reports Core Web Vitals.

See [Contributing](CONTRIBUTING.md) for builds, tests and screenshot regeneration. The [operations guide](docs/operations.md) covers data collection limits, backups, upgrades and regional agents.

## License

[MIT](LICENSE) © 2026 [ficusML](https://github.com/ficusML)
