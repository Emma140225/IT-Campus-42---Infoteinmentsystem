# main.py
# @SvSe

from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from core.models import DatabaseConnectionError, RecordNotFoundError
from core.ui_config_store import UIConfigStore
from nexus_db_manager import NexusDBManager
from push.listener import PostgresPushHub
from routers.admin_api import router as admin_api_router
from routers.monitor_api import router as monitor_api_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("frontend.main")

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

ui_config_store = UIConfigStore()
push_hub = PostgresPushHub(ui_config_store=ui_config_store)
db_manager = NexusDBManager(
    ui_config_store=ui_config_store,
    on_config_updated=push_hub.publish_event,
)
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Öffnet beim Start den DB-Pool sowie den Push-Hub und fährt beide beim Stoppen herunter."""
    logger.info("Starte NexusDBManager-Pool und PostgresPushHub...")
    application.state.db_manager = db_manager
    application.state.extractor = db_manager
    application.state.push_hub = push_hub
    await db_manager.connect()
    await push_hub.start()
    try:
        yield
    finally:
        logger.info("Fahre PostgresPushHub und NexusDBManager-Pool herunter...")
        await push_hub.stop()
        await db_manager.close()


app = FastAPI(
    title="NEXUSLIVE – IT-Campus 42 Info-Terminal",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(monitor_api_router)
app.include_router(admin_api_router)


@app.exception_handler(RecordNotFoundError)
async def handle_record_not_found(
    request: Request,
    exc: RecordNotFoundError,
) -> JSONResponse:
    """Gibt HTTP 404 zurück, wenn ein Modul oder statischer Eintrag nicht existiert."""
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


@app.exception_handler(ValueError)
async def handle_value_error(
    request: Request,
    exc: ValueError,
) -> JSONResponse:
    """Gibt HTTP 400 bei fachlichen Eingabefehlern wie ungültigen Datumsbereichen zurück."""
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={"detail": str(exc)},
    )


@app.exception_handler(DatabaseConnectionError)
async def handle_database_error(
    request: Request,
    exc: DatabaseConnectionError,
) -> JSONResponse:
    """Gibt HTTP 503 zurück, wenn PostgreSQL nicht erreichbar ist oder ein DB-Fehler auftritt."""
    logger.error("Datenbankfehler bei %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Datenbankverbindung derzeit nicht verfügbar."},
    )


@app.get("/events")
async def sse_events() -> StreamingResponse:
    """Stellt den Echtzeit-SSE-Stream für Änderungen aus PostgreSQL bereit."""
    return StreamingResponse(
        push_hub.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/", response_class=HTMLResponse)
async def monitor_view(request: Request) -> HTMLResponse:
    """Rendert die Kiosk-Oberfläche des Flur-Monitors aus dem Jinja2-Template."""
    return templates.TemplateResponse(request=request, name="monitor.html", context={})


@app.get("/admin", response_class=HTMLResponse)
async def admin_view(request: Request) -> HTMLResponse:
    """Rendert das Admin-Dashboard zur Verwaltung von Modulen und statischen Einträgen."""
    return templates.TemplateResponse(request=request, name="admin.html", context={})
