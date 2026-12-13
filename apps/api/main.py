import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from apps.agent.probe import target
from apps.api.stats import stats, traffic, vital_history
from apps.worker.discovery import candidate, clean, match
from apps.worker.tasks import accept, take
from packages.core.db import (
    Agent,
    Board,
    Config,
    Delivery,
    Job,
    Monitor,
    Route,
    Site,
    Slot,
    Vital,
    digest,
    now,
    put,
    read,
    tx,
)

demo = os.getenv("FICUSPULSE_DEMO") == "1"
if demo and not (
    os.getenv("DATABASE_URL", "").startswith("sqlite:///")
    and os.getenv("DATABASE_URL", "").endswith("/ficuspulse-demo.db")
):
    raise RuntimeError("Demo requires its own ficuspulse-demo.db")
app = FastAPI(title="FicusPulse", version="0.1.0", docs_url=None if demo else "/docs")
base = "/api/v1"


def fail(detail, status=400):
    raise HTTPException(status, detail)


def db():
    with tx() as s:
        yield s


def signed(req, s):
    auth = read(s, "session", {})
    return auth.get("until", 0) > now() and hmac.compare_digest(
        auth["hash"], digest(req.cookies.get("ficuspulse", ""))
    )


def admin(req: Request, s=Depends(db)):
    if demo and (not read(s, "fixture") or read(s, "owner")):
        fail("Missing demo fixture", 403)
    if not demo and not signed(req, s):
        fail("Sign in to continue", 401)
    return s


@app.middleware("http")
async def protect(req, call_next):
    path = req.url.path
    rum = path.startswith(base + "/rum/")
    if req.method not in ("GET", "HEAD", "OPTIONS"):
        if demo:
            return JSONResponse({"detail": "Read-only demo"}, 403)
        if (
            not rum
            and not path.startswith(base + "/agent/")
            and req.headers.get("x-ficuspulse") != "1"
        ):
            return JSONResponse({"detail": "Expected same-origin request"}, 403)
    if rum and req.method == "OPTIONS":
        res = Response(status_code=204)
    else:
        res = await call_next(req)
    if rum or path == "/rum.js":
        res.headers["Access-Control-Allow-Origin"] = "*"
        res.headers["Access-Control-Allow-Methods"] = "POST, GET, OPTIONS"
        res.headers["Access-Control-Allow-Headers"] = "Content-Type"
    if path.startswith(base):
        res.headers["Cache-Control"] = "no-store"
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "no-referrer"
    return res


@app.exception_handler(IntegrityError)
async def conflict(req, exc):
    return JSONResponse({"detail": "Already exists. Refresh and retry."}, 409)


@app.get(base + "/session")
def session(req: Request, s=Depends(db)):
    return dict(
        demo=demo, setup=not demo and not read(s, "owner"), authenticated=demo or signed(req, s)
    )


class Credentials(BaseModel):
    password: str = Field(min_length=12, max_length=256)
    setup_key: str = ""


@app.post(base + "/session")
def login(v: Credentials, res: Response, s=Depends(db)):
    owner = read(s, "owner")
    if not owner:
        key = os.getenv("FICUSPULSE_SETUP_KEY")
        if not key or not hmac.compare_digest(key.encode(), v.setup_key.encode()):
            fail("Invalid setup key", 403)
    salt = owner["salt"] if owner else secrets.token_hex(16)
    hashed = hashlib.scrypt(
        v.password.encode(), salt=salt.encode(), n=2**15, r=8, p=2, maxmem=128 * 1024**2
    ).hex()
    if not owner:
        s.add(Config(key="owner", data=dict(salt=salt, hash=hashed)))
    elif not hmac.compare_digest(owner["hash"], hashed):
        fail("Incorrect password", 401)
    token = secrets.token_urlsafe(32)
    put(s, "session", dict(hash=digest(token), until=now() + 86400 * 7))
    res.set_cookie(
        "ficuspulse",
        token,
        httponly=True,
        samesite="strict",
        secure=os.getenv("SECURE_COOKIE") == "1",
        max_age=86400 * 7,
    )
    return {"ok": True}


@app.delete(base + "/session")
def logout(res: Response, s=Depends(admin)):
    put(s, "session", {})
    res.delete_cookie("ficuspulse")
    return {"ok": True}


@app.get(base + "/overview")
def overview(hours: int = 24, region: str = "", s=Depends(admin)):
    return stats(s, max(1, min(720, hours)), region)


class Settings(BaseModel):
    interval: int = Field(60, ge=10, le=86400)
    timeout: int = Field(8, ge=1, le=60)
    selector: str = Field("", max_length=200)
    threshold: int = Field(2000, gt=0, le=120000)
    confirm: int = Field(3, ge=2, le=20)
    recovery: int = Field(3, ge=1, le=20)
    cert_days: int = Field(7, ge=0, le=90)
    anomaly: bool = True
    regions: list[str] = Field(default_factory=lambda: ["local"], min_length=1, max_length=50)
    rule: Literal["majority", "any", "all", "count"] = "majority"
    count: int = Field(1, ge=1)

    @model_validator(mode="after")
    def valid(self):
        if self.interval < self.timeout + 2:
            raise ValueError("Interval must exceed timeout by at least 2 s")
        if len(set(self.regions)) != len(self.regions) or (
            self.rule == "count" and self.count > len(self.regions)
        ):
            raise ValueError("Check region threshold")
        return self


class MonitorInput(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[^\r\n]+$")
    url: str = Field(max_length=2048)
    settings: Settings = Field(default_factory=Settings)


def validate_url(url):
    try:
        u = target(url)
    except Exception:
        fail("Use a valid HTTP(S) URL. Custom ports need an approved host.")
    if u.query:
        fail("Please remove URL parameters")
    return u


def validate_monitor(v, s):
    validate_url(v.url)
    if set(v.settings.regions) - {"local", *s.scalars(select(Agent.name))}:
        fail("Unknown agent")


@app.post(base + "/monitors")
def create_monitor(v: MonitorInput, s=Depends(admin)):
    validate_monitor(v, s)
    m = Monitor(**v.model_dump())
    s.add(m)
    s.flush()
    return dict(id=m.id)


def monitor(s, id):
    m = s.get(Monitor, id, with_for_update=True)
    if not m or m.archived:
        fail("No such monitor", 404)
    return m


@app.put(base + "/monitors/{id}")
def edit_monitor(id: int, v: MonitorInput, s=Depends(admin)):
    validate_monitor(v, s)
    m = monitor(s, id)
    if m.url != v.url:
        fail("Create a new monitor for a different URL")
    if m.settings["selector"] != v.settings.selector:
        fail("Create a separate monitor for a new check type or selector")
    if m.settings["regions"] != v.settings.regions:
        m.streaks = {
            k: {"active": v.get("active", False)}
            for k, v in m.streaks.items()
            if isinstance(v, dict)
        }
    m.settings = v.settings.model_dump()
    m.name = v.name
    return {"ok": True}


@app.post(base + "/monitors/{id}/{action}")
def toggle(id: int, action: Literal["pause", "resume", "archive"], s=Depends(admin)):
    m = monitor(s, id)
    m.active = action == "resume"
    m.archived = action == "archive"
    if m.active:
        m.due = now() + 1
    else:
        last = s.scalar(select(Slot).filter_by(mid=id).order_by(Slot.ts.desc()).limit(1))
        if last:
            last.seconds = max(0, min(last.seconds, now() - last.ts))
            last.complete = True
    return {"ok": True}


@app.get(base + "/monitors/{id}/samples")
def samples(id: int, s=Depends(admin)):
    return [
        dict(region=j.region, ts=r.ts, result=j.result, anomaly=r.anomalous)
        for j, r in s.execute(
            select(Job, Slot)
            .join(Slot, Slot.id == Job.slot)
            .where(Slot.mid == id)
            .order_by(Slot.ts.desc())
            .limit(120)
        )
    ]


class AgentInput(BaseModel):
    name: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


@app.post(base + "/agents")
def add_agent(v: AgentInput, s=Depends(admin)):
    if v.name == "local":
        fail("Local name reserved")
    key = secrets.token_urlsafe(32)
    s.add(Agent(**v.model_dump(), key=digest(key)))
    s.flush()
    return {"key": key}


@app.delete(base + "/agents/{id}")
def remove_agent(id: int, s=Depends(admin)):
    a = s.get(Agent, id)
    if not a:
        fail("Agent not found", 404)
    if any(
        a.name in m.settings["regions"]
        for m in s.scalars(select(Monitor).where(Monitor.archived == False))
    ):
        fail("Remove this agent from monitors first")
    s.delete(a)
    return {"ok": True}


def agent(req: Request, s=Depends(db)):
    key = req.headers.get("Authorization", "").removeprefix("Bearer ")
    a = s.scalar(select(Agent).filter_by(key=digest(key)))
    if not a:
        fail("Unknown agent", 401)
    a.seen = now()
    return a.name


@app.post(base + "/agent/jobs")
def jobs(name=Depends(agent), s=Depends(db)):
    return take(s, name)


class Sample(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    ok: bool | None
    code: int | None = None
    reason: str = Field("", max_length=160)
    error: str | None = None
    ms: float | None = Field(None, ge=0)
    dns: float | None = None
    tcp: float | None = None
    tls: float | None = None
    headers_ms: float | None = None
    tls_expiry: int | None = None
    redirects: int | None = None


class Answer(BaseModel):
    id: int
    result: Sample


@app.post(base + "/agent/results")
def agent_result(v: Answer, name=Depends(agent), s=Depends(db)):
    if not accept(s, name, v.id, v.result.model_dump()):
        fail("Job expired or unknown", 409)
    return {"ok": True}


class SiteInput(BaseModel):
    origin: str
    sitemap: str = ""


@app.post(base + "/sites")
def add_site(v: SiteInput, s=Depends(admin)):
    u = validate_url(v.origin)
    origin = f"{u.scheme}://{u.netloc}"
    if v.sitemap and not v.sitemap.startswith(origin + "/"):
        fail("Sitemap must be on the same origin")
    s.add(Site(origin=origin, sitemap=v.sitemap, token=secrets.token_urlsafe(18)))
    s.flush()
    return {"ok": True}


@app.get(base + "/pages")
def pages(hours: int = 24, s=Depends(admin)):
    return traffic(s, min(720, max(1, hours)))


@app.post(base + "/sites/{id}/sync")
def sync(id: int, s=Depends(admin)):
    site = s.get(Site, id)
    if not site or not site.sitemap:
        fail("Missing sitemap")
    site.next_sync = 0
    return {"ok": True}


class PathInput(BaseModel):
    path: str


@app.post(base + "/sites/{id}/routes")
def add_route(id: int, v: PathInput, s=Depends(admin)):
    if not s.get(Site, id) or not clean(v.path):
        fail("Invalid site or path")
    candidate(s, id, v.path, "Manual")
    return {"ok": True}


@app.post(base + "/route/{id}/{mode}")
def route(id: int, mode: Literal["public", "private", "ignored", "pending"], s=Depends(admin)):
    r = s.get(Route, id)
    if not r:
        fail("Route missing", 404)
    if mode == "private" and ":id" not in r.path:
        fail("Use a template like /account/:id")
    r.mode = mode
    return {"ok": True}


def source(token, req, s):
    site = s.scalar(select(Site).filter_by(token=token))
    if not site or site.origin != req.headers.get("origin"):
        fail("Origin not registered", 403)
    return site


@app.get(base + "/rum/{token}")
def config(token: str, req: Request, s=Depends(db)):
    site = source(token, req, s)
    return [
        dict(id=r.id, path=r.path, mode=r.mode)
        for r in s.scalars(select(Route).filter_by(site=site.id))
        if r.mode in ("public", "private")
    ]


class RumEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    route: int
    path: str = Field(max_length=400)
    device: Literal["mobile", "desktop"]
    metric: Literal["LCP", "INP", "CLS"]
    value: float = Field(ge=0, le=1000000)
    measurement: str = Field(max_length=80, min_length=5, pattern="^[a-zA-Z0-9_-]+$")


@app.post(base + "/rum/{token}/discover")
def discovery(token: str, v: PathInput, req: Request, s=Depends(db)):
    site = source(token, req, s)
    if not clean(v.path) or re.search(r"[0-9]", v.path):
        fail("Provide a static public template")
    candidate(s, site.id, v.path, "RUM")
    return {"ok": True}


@app.post(base + "/rum/{token}/events")
def ingest(token: str, v: RumEvent, req: Request, s=Depends(db)):
    site = source(token, req, s)
    r = s.get(Route, v.route)
    if (
        not r
        or r.site != site.id
        or not clean(v.path)
        or r.mode not in ("private", "public")
        or not match(r.path, v.path)
    ):
        fail("Unconfirmed path")
    if r.mode == "private" and r.path != v.path:
        fail("Expected template")
    old = s.scalar(
        select(Vital).filter_by(site=site.id, measurement=v.measurement, metric=v.metric)
    )
    if v.path != r.path and any(
        match(rule.path, v.path)
        for rule in s.scalars(select(Route).filter_by(site=site.id, mode="private"))
    ):
        fail("Expected private template")
    if old:
        old.value = v.value
    else:
        s.add(Vital(site=site.id, **v.model_dump()))
    return {"ok": True}


class Panel(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    version: int = 1
    widgets: list[dict] = Field(max_length=24)


@app.post(base + "/boards")
def create_board(v: Panel, s=Depends(admin)):
    b = Board(**v.model_dump())
    s.add(b)
    s.flush()
    return dict(id=b.id)


@app.put(base + "/boards/{id}")
def save_board(id: int, v: Panel, s=Depends(admin)):
    res = s.execute(
        update(Board)
        .where(Board.id == id, Board.version == v.version)
        .values(name=v.name, widgets=v.widgets, version=v.version + 1)
    )
    if not res.rowcount:
        fail("Board changed. Refresh first.", 409)
    return {"ok": True}


@app.delete(base + "/boards/{id}")
def delete_board(id: int, s=Depends(admin)):
    b = s.get(Board, id)
    if b:
        s.delete(b)
    return {"ok": True}


@app.get(base + "/channels")
def channels(s=Depends(admin)):
    return list(read(s, "channels", {}))


@app.post(base + "/channels/{channel}")
def configure(
    channel: Literal["webhook", "email", "telegram"], body: dict[str, str], s=Depends(admin)
):
    settings = read(s, "channels", {}).copy()
    if not body:
        settings.pop(channel, None)
    else:
        needed = {
            "webhook": ["url"],
            "email": ["sender", "recipient", "host"],
            "telegram": ["chat", "token"],
        }[channel]
        if not all(body.get(k) for k in needed):
            fail("Missing fields")
        if channel == "webhook":
            if not body["url"].startswith("https://"):
                fail("Use HTTPS")
            try:
                target(body["url"])
            except Exception:
                fail("Invalid webhook")
        settings[channel] = body
    put(s, "channels", settings)
    return {"ok": True}


@app.post(base + "/delivery/{id}/retry")
def retry(id: int, s=Depends(admin)):
    d = s.get(Delivery, id)
    if not d or d.status != "failed":
        fail("Delivery not failed")
    d.due = now()
    d.status = "queued"
    d.attempts = 0
    return {"ok": True}


@app.get(base + "/routes/{id}/history")
def history(
    id: int,
    path: str,
    hours: int = 24,
    metric: Literal["LCP", "INP", "CLS"] = "LCP",
    s=Depends(admin),
):
    if hours not in (1, 24, 168, 720):
        fail("Unknown period")
    return vital_history(s, id, path, hours, metric)


dist = Path(__file__).resolve().parents[1] / "web" / "dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="web")
