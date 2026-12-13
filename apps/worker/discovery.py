import re
from urllib.parse import urlsplit

from defusedxml.ElementTree import fromstring
from sqlalchemy import select

from apps.agent.probe import request, target
from packages.core.db import Route, now


def clean(path):
    return (
        len(path) <= 400
        and re.fullmatch(r"/[A-Za-z0-9_:/.-]*", path)
        and "//" not in path
        and ".." not in path
        and all(":" not in x or x == ":id" for x in path.split("/"))
    )


def match(pattern, path):
    a, b = pattern.split("/"), path.split("/")
    return len(a) == len(b) and all(x == y or (x == ":id" and y) for x, y in zip(a, b))


def candidate(s, site, path, source):
    if not clean(path):
        return
    route = s.scalar(select(Route).filter_by(site=site, path=path))
    if route:
        if source not in route.sources:
            route.sources = [*route.sources, source]
    else:
        s.add(Route(site=site, path=path, sources=[source], mode="pending"))


def fetch_map(origin, link):
    pending = [link]
    seen = set()
    paths = set()
    while pending:
        url = pending.pop()
        if url in seen:
            continue
        if len(seen) >= 20:
            raise ValueError("Sitemap index limit reached")
        seen.add(url)
        u = target(url)
        if f"{u.scheme}://{u.netloc}" != origin:
            continue
        status, xml = request(url, 10, 5_000_000)
        if not status["ok"]:
            raise ValueError(status["reason"])
        node = fromstring(xml)
        for child in list(node):
            value = child.findtext("{*}loc")
            if not value:
                continue
            parsed = urlsplit(value)
            if f"{parsed.scheme}://{parsed.netloc}" != origin:
                continue
            if child.tag.split("}")[-1] == "sitemap":
                pending.append(value)
            elif clean(parsed.path):
                paths.add(parsed.path)
            if len(paths) > 10000:
                raise ValueError("Sitemap limit is 10,000 URLs")
    return paths


def import_paths(s, site, paths):
    existing = {r.path: r for r in s.scalars(select(Route).filter_by(site=site.id))}
    for path in sorted(paths):
        group = re.sub(r"(?<=/)[0-9]+(?=/|$)", ":id", path)
        for value, source in [(path, "Sitemap")] + ([(group, "Pattern")] if group != path else []):
            r = existing.get(value)
            if not r:
                existing[value] = Route(site=site.id, path=value, sources=[source], mode="pending")
                s.add(existing[value])
            elif source not in r.sources:
                r.sources = [*r.sources, source]
    site.last_sync = now()
    site.error = None
