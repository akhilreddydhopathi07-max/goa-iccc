import logging
import os
import threading
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .db import Base, SessionLocal, engine
from .routers import assets, auth, core, dashboard, field, incidents, noc, personnel, records, risk

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("goa-iccc")
s = get_settings()

app = FastAPI(title=s.app_name, version="2.1.0",
              description="Goa Agni Rakhonn — Integrated Goa Fire & Emergency Services Platform (modules M1–M9).")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",")], allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])


@app.middleware("http")
async def timing(request: Request, call_next):
    t0 = time.perf_counter()
    resp = await call_next(request)
    if request.url.path.startswith("/api"):
        core.record_latency(request.url.path, (time.perf_counter() - t0) * 1000, resp.status_code)
    return resp


for r in (auth, core, records, personnel, assets, incidents, field, dashboard, noc, risk):
    app.include_router(r.router)

SCHEMA_VERSION = "2.1-sme"
STATE = {"ready": False, "message": "starting", "version": "2.1"}


@app.get("/api/status")
def status():
    return {"service": s.app_name, **STATE}


def bootstrap():
    from .ai import pdm, risk_model
    from sqlalchemy import inspect, text
    from .models import AppMeta, RiskRun, Station
    from .routers import assets as assets_router
    if s.demo_mode:
        # Demo environments are rebuilt when the data model changes (synthetic data only; never in production).
        insp = inspect(engine)
        current = None
        if insp.has_table("app_meta"):
            with engine.connect() as c:
                r = c.execute(text("select value from app_meta where key='schema_version'")).first()
                current = r[0] if r else None
        if insp.has_table("stations") and current != SCHEMA_VERSION:
            STATE["message"] = "rebuilding demo database for the new version"
            log.warning("Demo schema %s -> %s: rebuilding synthetic database", current, SCHEMA_VERSION)
            with engine.begin() as c:
                c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        if s.demo_mode and db.query(Station).count() == 0:
            STATE["message"] = "seeding synthetic Goa data"
            from .seed import seed
            log.info("Seeded: %s", seed(db))
        if not db.get(AppMeta, "schema_version"):
            db.add(AppMeta(key="schema_version", value=SCHEMA_VERSION))
            db.commit()
        STATE["message"] = "training predictive maintenance model"
        assets_router._last_training = pdm.train_and_predict(db)
        if db.query(RiskRun).count() == 0:
            STATE["message"] = "training fire risk model"
            risk_model.train_and_forecast(db)
        STATE.update(ready=True, message="ready")
        log.info("Bootstrap complete")
    except Exception as e:  # noqa: BLE001
        log.exception("Bootstrap failed")
        STATE["message"] = f"bootstrap error: {e}"
    finally:
        db.close()


@app.on_event("startup")
def on_start():
    threading.Thread(target=bootstrap, daemon=True).start()


DOWNLOADS = Path(__file__).resolve().parent / "downloads"


@app.get("/downloads/{name}", include_in_schema=False)
def download(name: str):
    """Demo pack and other published files (ZIP only)."""
    f = (DOWNLOADS / name).resolve()
    if f.parent != DOWNLOADS.resolve() or not f.is_file() or f.suffix.lower() != ".zip":
        from fastapi import HTTPException
        raise HTTPException(404, "Not found")
    return FileResponse(f, media_type="application/zip", filename=f.name)


# Serve the built frontend when present (single-service deploy option)
DIST = Path(os.getenv("FRONTEND_DIST", Path(__file__).resolve().parents[2] / "frontend" / "dist"))
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        f = DIST / full_path
        if full_path and f.is_file():
            return FileResponse(f)
        return FileResponse(DIST / "index.html")
