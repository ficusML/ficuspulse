import { onCLS, onINP, onLCP } from "web-vitals";
// The application explicitly supplies public templates, never infer them from private paths.
const tag = document.currentScript;
const root = new URL(tag.src).origin + "/api/v1/rum/" + tag.dataset.site;
const options = { credentials: "omit", referrerPolicy: "no-referrer" };
function send(kind, payload) {
  fetch(root + "/" + kind, {
    ...options,
    method: "POST",
    headers: { "Content-Type": "application/json" },
    keepalive: true,
    body: JSON.stringify(payload),
  }).catch(() => {});
}
const path = location.pathname;
const template = tag.dataset.template;
const matches = (p) =>
  p.split("/").length === path.split("/").length &&
  p.split("/").every((v, i) => v === ":id" || v === path.split("/")[i]);
fetch(root, options)
  .then((r) => r.json())
  .then((routes) => {
    const active = routes
      .filter((r) => matches(r.path))
      .sort(
        (a, b) =>
          Number(b.mode === "private") - Number(a.mode === "private") ||
          Number(a.path.includes(":id")) - Number(b.path.includes(":id")),
      );
    if (!active.length) {
      if (template && matches(template) && /^\/[A-Za-z_:/.-]*$/.test(template))
        send("discover", { path: template });
      return;
    }
    const route = active[0];
    const record = (metric) =>
      send("events", {
        route: route.id,
        path: route.mode === "public" ? path : route.path,
        device: innerWidth < 768 ? "mobile" : "desktop",
        metric: metric.name,
        value: metric.value,
        measurement: metric.id,
      });
    [onLCP, onINP, onCLS].forEach((fn) => fn(record));
  })
  .catch(() => {});
