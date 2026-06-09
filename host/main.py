"""
LAN Notification System — Host Server Entry Point.

Starts FastAPI with:
- Client API routes (register, heartbeat, polling, acknowledge)
- Admin API routes (notifications CRUD, clients, delivery status)
- Admin web dashboard (Jinja2 templates)
- Background scheduler for timed notifications and cleanup
"""
import sys
import os
import asyncio
import logging

# Add project root to path so shared module is importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from host.database import init_db
from host.scheduler import scheduler_loop
from host.routes.clients import router as clients_router
from host.routes.notifications import router as notifications_router
from host.routes.dashboard import router as dashboard_router
from host.routes.ads import router as ads_router
from host.routes.heads import router as heads_router


# ─── Logging Setup ──────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s │ %(name)-28s │ %(levelname)-7s │ %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("lan_notify")


# ─── Application Lifespan ───────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize DB and start background scheduler on startup."""
    logger.info("═" * 60)
    logger.info("  LAN Notification System — Host Server")
    logger.info("═" * 60)

    # Initialize database tables
    init_db()
    logger.info("Database initialized")

    # Start background scheduler
    scheduler_task = asyncio.create_task(scheduler_loop())
    logger.info("Background scheduler started")

    yield

    # Shutdown
    scheduler_task.cancel()
    try:
        await scheduler_task
    except asyncio.CancelledError:
        pass
    logger.info("Server shutting down")


# ─── FastAPI App ────────────────────────────────────────────────
app = FastAPI(
    title="LAN Notification System",
    description="Centralized persistent notification system for Windows LAN",
    version="1.0.0",
    lifespan=lifespan,
)

# Mount static files
app.mount("/static", StaticFiles(directory="host/static"), name="static")

# Include routers
app.include_router(clients_router)
app.include_router(notifications_router)
app.include_router(dashboard_router)
app.include_router(ads_router)
app.include_router(heads_router)



# ─── Health Check ───────────────────────────────────────────────
@app.get("/health")
def health_check():
    return {"status": "ok", "service": "lan-notify-host"}


# ─── Run with Uvicorn ───────────────────────────────────────────
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "host.main:app",
        host="0.0.0.0",
        port=8000,
        reload=False,
        log_level="info",
    )
