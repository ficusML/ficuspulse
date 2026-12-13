# Contributing to FicusPulse

Run the [local demo](README.md#try-the-demo) first. It installs the locked dependencies and builds the client and visitor script. Keep the Python environment active and run the commands below from the repository root.

## Where to make changes

| Path | Responsibility |
| --- | --- |
| [apps/web](apps/web) | React, TypeScript, chart rendering and dashboard layouts |
| [apps/api](apps/api) | FastAPI routes, session management and analytics queries |
| [apps/worker](apps/worker) | Scheduling, discovery, incident evaluation and notification retries |
| [apps/agent](apps/agent) | Local and remote HTTP and browser checks |
| [packages/core](packages/core) | Database models, availability rules and time calculations |
| [packages/rum](packages/rum) | Visitor script bundled during the web build |
| [deploy/migrations](deploy/migrations) | Alembic migrations |

Rebuild the client after editing the UI or visitor script. The API serves files from `apps/web/dist`. The running workspace exposes its [API schema](http://127.0.0.1:8410/docs).

## Checks

```sh
python -m playwright install chromium
(cd apps/web && pnpm build)
ruff check apps packages scripts tests manage.py
RUN_BROWSER_TESTS=1 python -m pytest -q
```

Set `CHROMIUM_PATH` to an existing Chromium executable if you prefer to use a local browser. On Linux, Playwright may also require system libraries. The [CI workflow](.github/workflows/checks.yml) installs them with `--with-deps`.

### End-to-end test

Use an empty, disposable database. This test creates an owner and test monitors, starts a local website and API on ports 18412 and 18410, exercises browser checks and a second agent, and restarts the server to verify persistence.

```sh
(
  set -e
  export DATABASE_URL="sqlite:///$(mktemp -d)/smoke.db"
  alembic upgrade head
  alembic check
  python tests/smoke.py
)
```

CI runs this scenario against PostgreSQL 17 and also checks the Compose configuration and Docker image build.

## Screenshots

Start `python manage.py demo` on port 8411. In another terminal, activate the same environment and run the capture script with Chromium installed.

```sh
source .venv/bin/activate
python scripts/screenshots.py
```

The script verifies demo mode before capturing the [gallery](docs/screenshots/README.md). Check the charts, text and mobile layout before committing the images. Keep private site URLs, account details and tokens out of screenshots and logs.

## Pull requests

Explain the user-visible change and how you tested it. Include a regression test for changes to availability, coverage or incident rules. For schema changes, include an Alembic migration and document upgrade steps. For UI changes, show the affected view with demo data.
