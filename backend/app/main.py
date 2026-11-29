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

app = FastAPI(title=s.app_name, version="2.0.0",
              description="Goa ICCC — integrated digital platform for Goa Fire & Emergency Services (modules M1–M9).")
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

STATE = {"ready": False, "message": "starting", "version": "2.0"}


@app.get("/api/status")
def status():
    return {"service": s.app_name, **STATE}


def bootstrap():
    from .ai import pdm, risk_model
    from .models import RiskRun, Station
    from .routers import assets as assets_router
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        if s.demo_mode and db.query(Station).count() == 0:
            STATE["message"] = "seeding synthetic Goa data"
            from .seed import seed
            log.info("Seeded: %s", seed(db))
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
