"""YT Shorts Autopilot FastAPI Application Entry Point."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import get_session_factory, init_db
from app.models import AdminUser, Clip
from app.routers import auth, clips, connections, core, runs, sources
from app.security import SecretRedactingFilter, hash_password
from app.services.demo import seed_demo_data
from app.services.scheduler import start_scheduler, stop_scheduler
from app.services.settings_service import get_or_create_app_settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
# Install global secret redaction filter on every handler
_redactor = SecretRedactingFilter()
logging.getLogger().addFilter(_redactor)
for _h in logging.getLogger().handlers:
    _h.addFilter(_redactor)


def _bootstrap_initial_state() -> None:
    cfg = get_settings()
    init_db()
    db = get_session_factory()()
    try:
        app_settings = get_or_create_app_settings(db)

        # Optional headless admin bootstrap via env vars for cloud deployments
        if db.query(AdminUser).count() == 0 and cfg.admin_password_env:
            uname = (cfg.admin_username_env or "admin").strip().lower()
            pw_hash, salt = hash_password(cfg.admin_password_env)
            db.add(AdminUser(username=uname, password_hash=pw_hash, salt=salt))
            db.commit()

        # Seed Demo Mode automatically on first run so the app opens full and explorable
        if app_settings.demo_mode and db.query(Clip).count() == 0:
            seed_demo_data(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _bootstrap_initial_state()
    start_scheduler()
    try:
        yield
    finally:
        stop_scheduler()


def create_app() -> FastAPI:
    cfg = get_settings()
    application = FastAPI(
        title=cfg.app_name,
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(auth.router)
    application.include_router(core.router)
    application.include_router(connections.router)
    application.include_router(sources.router)
    application.include_router(runs.router)
    application.include_router(clips.router)

    dist_dir = cfg.frontend_dist_dir
    assets_dir = dist_dir / "assets"
    if assets_dir.exists():
        application.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint nahi mila.")
        if dist_dir.exists():
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and dist_dir.resolve() in candidate.parents:
                return FileResponse(str(candidate))
            index_file = dist_dir / "index.html"
            if index_file.exists():
                return FileResponse(str(index_file))
        return {
            "app": cfg.app_name,
            "status": "backend_running",
            "hint": "Frontend build missing. Run `cd frontend && npm run build`.",
        }

    return application


app = create_app()
