# Operating FicusPulse 0.1

## Scope and trust boundary

Use only with sites you administer or have permission to monitor. Keep the administration interface on a trusted network. The application is an early single-owner build. One active sign-in is stored per installation. A new login replaces the previous session. Notifications are stored in the database, including channel configuration. Treat database files, backups and environment variables as private.

The standalone runner uses port 8410 and starts a worker as a child process. Compose keeps the worker separate. Use one scheduler. Browser jobs start a fresh Chromium process per check, so limit their frequency on small hosts. The dashboard polls every 15 seconds. The client supports up to 30 days per query. Raw data is retained until the operator removes or archives the database. Large installations require a retention plan and load tests.

For production planning, isolate browser processes, limit access to the administration endpoints, use HTTPS and set SECURE_COOKIE=1 behind TLS. Only visitor script routes and ingestion need to be reachable from visitors. The public ingestion identifier is not an administrator credential. Limit request rates and body sizes at the proxy. The installation cannot notify you while the central application is offline. Use separate infrastructure to monitor it.

## Measurements and incidents

HTTP checks request one approved URL, follow same-origin redirects only and record the time to receive response headers. Phase times for redirected requests describe the final hop. They do not measure asset download time. Browser checks use a CSS selector and record elapsed time until it becomes visible. A browser startup failure is treated as a missing observation.

The built-in latency baseline uses the last 60 accepted monitor interval medians, with at least 30 before it starts. Its upper limit is median + max(5.2 × MAD, 100 ms). It does not account for weekly seasonality. A manual limit still applies while the history is short. Configurable confirmation applies to latency. An HTTP availability outage uses the chosen rule for the current region interval. Recovery waits for the selected number of consecutive passing intervals. Intervals without a verdict interrupt the streak.

Real-user metrics use web-vitals. Missing interactions leave INP empty. Mobile and desktop are viewport categories split at 768 pixels. Automatic discovery can receive a website-provided public template on the script tag. Unknown private paths are skipped. The script does not use a persistent user ID. RUM covers document loads, not arbitrary client-side route changes. Historical data is not automatically removed by changing a route's collection mode.

Sitemaps must be on the site's origin. The importer accepts plain XML with up to 20 files, 5 MB per file and 10,000 paths per sync. Reconciliation runs daily or after a manual sync. Only simple ASCII paths are supported. Neither discovery source activates HTTP checks.

## Remote agent

Create a region in **Agents**, copy its one-time key and provision a separate machine with Python and the locked dependencies. Install Chromium if browser checks are assigned. Set FICUSPULSE_SERVER to the central server HTTPS origin and FICUSPULSE_AGENT_KEY to the issued key in the process environment. Run the following in the repository root.

```sh
python -m apps.agent.main
```

The agent requests assignments from the server. It never needs a database connection. Include its region in a monitor to start receiving tasks. On removal, first detach the region from all monitors, then revoke the key. Test with an additional point on another network before using it as evidence of regional reachability.

## Backups and upgrades

For PostgreSQL keep the backup outside the repository. The following example dumps to the parent directory and restores to a fresh scratch database on the same Compose cluster. Do not reuse the scratch name for a live database.

```sh
docker compose exec -T db pg_dump -U ficuspulse -Fc ficuspulse > ../ficuspulse.backup
docker compose exec -T db createdb -U ficuspulse restore_check
docker compose exec -T db pg_restore -U ficuspulse --exit-on-error -d restore_check < ../ficuspulse.backup
docker compose exec -T db psql -U ficuspulse -d restore_check -c 'SELECT count(*) FROM monitors'
```

Back up before each upgrade and verify the restored record counts. Stop the worker and API, build the new image, then start the services. The migration service runs before the API and worker. Retain the previous image and its matching backup for rollback. For SQLite stop both processes before copying the database or use SQLite's online backup API.
