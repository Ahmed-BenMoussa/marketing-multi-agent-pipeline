"""
FastAPI entry point. The desktop app talks only to this API -- it never
calls the LangGraph pipeline or calendar_store directly.

Run with: uvicorn api.main:app --reload --port 8000
"""

import os
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from api.routes import calendar_routes, posts_routes, images_routes
from api.services.auto_trigger_service import check_and_trigger
from calendar_store.store import init_db as init_calendar_db
from config import ACTIVE_CLIENT_IDS, AUTO_TRIGGER_INTERVAL_MINUTES, IMAGES_DIR
from posts_store.store import init_db as init_posts_db
from trigger_store.store import init_db as init_trigger_db
from utils.logger import get_logger

logger = get_logger("APIMain")

app = FastAPI(title="Marketing Agent Pipeline API")

# Electron's renderer process runs on a local origin during dev;
# tighten this to the packaged app's actual origin in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(calendar_routes.router)
app.include_router(posts_routes.router)
app.include_router(images_routes.router)

# Serves each client's raw image files (same folder Agent1 reads from --
# integrations/client_db.py) so the desktop app's Galerie can render them
# directly via <img src>. api/services/images_service.py returns matching
# relative URLs ("/static/images/{client_id}/{filename}").
os.makedirs(IMAGES_DIR, exist_ok=True)
app.mount("/static/images", StaticFiles(directory=IMAGES_DIR), name="images")

# Proactively starts a pipeline run for each client on a schedule,
# instead of only ever reacting to an explicit "create a post now" click.
# This scheduler no longer decides WHETHER something new happened (a
# client event, a public holiday, a detected trend) -- it just starts
# runs; Agent2 makes that call mid-pipeline (see
# agents/agent2_prompt_composer.py and api/services/auto_trigger_service.py).
# Runs in its own thread, separate from FastAPI's request handling.
scheduler = BackgroundScheduler()


def _run_auto_trigger_tick():
    for client_id in ACTIVE_CLIENT_IDS:
        try:
            check_and_trigger(client_id)
        except Exception:
            logger.exception(f"Auto-trigger tick failed for client '{client_id}'")


@app.on_event("startup")
def on_startup():
    init_calendar_db()
    init_posts_db()
    init_trigger_db()

    scheduler.add_job(
        _run_auto_trigger_tick,
        "interval",
        minutes=AUTO_TRIGGER_INTERVAL_MINUTES,
        id="auto_trigger_tick",
        next_run_time=datetime.now(),  # also fire once immediately on startup
    )
    scheduler.start()


@app.on_event("shutdown")
def on_shutdown():
    scheduler.shutdown()


@app.post("/posts/check-triggers")
def manual_trigger_check(client_id: str):
    """Manual/test hook: runs one auto-trigger tick for a client right
    now instead of waiting for the next scheduled interval. Useful for
    demoing or verifying the feature without waiting up to
    AUTO_TRIGGER_INTERVAL_MINUTES.

    Whether this actually produces a post is now decided by Agent2 in the
    background (see agents/agent2_prompt_composer.py), so this only
    returns the post_id to poll -- GET /posts/{post_id}/status. If Agent2
    found nothing new, that post_id will simply stop existing shortly
    after (see pipeline_trigger_service._discard_post)."""
    post_id = check_and_trigger(client_id)
    return {"post_id": post_id}


@app.get("/health")
def health():
    return {"status": "ok"}
