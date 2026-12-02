# main.py
# @SvSe

# Standardbibliotheks- und Typ-Imports für Logging, Lebenszyklus und Dateipfade
from __future__ import annotations

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

# FastAPI-Komponenten für Routing, HTTP-Antworten, statische Dateien und Templates
from fastapi import FastAPI, Request, status
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# Projektinterne Module für Datenbankzugriff, Push-Events und API-Router
from core.models import DatabaseConnectionError, RecordNotFoundError
from core.ui_config_store import UIConfigStore
from nexus_db_manager import NexusDBManager
from push.listener import PostgresPushHub
from routers.admin_api import router as admin_api_router
from routers.monitor_api import router as monitor_api_router

# Grundkonfiguration des Loggings für den gesamten Frontend-Dienst
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("frontend.main")

# Verzeichnispfade für statische Assets (CSS/JS) und Jinja2-HTML-Templates
BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"

# Zentrale Instanzen für UI-Konfiguration, Echtzeit-Push-Hub, DB-Manager und Templates
ui_config_store = UIConfigStore()
push_hub = PostgresPushHub(ui_config_store=ui_config_store)
db_manager = NexusDBManager(
    ui_config_store=ui_config_store,
    on_config_updated=push_hub.publish_event,
)
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


# Lebenszyklus-Manager zum geordneten Starten und Beenden von DB-Pool und Push-Hub
@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncGenerator[None, None]:
    """Öffnet beim Start den DB-Pool sowie den Push-Hub und fährt beide beim Stoppen herunter."""
    # Referenzen im App-State ablegen und Verbindungen herstellen
    logger.info("Starte NexusDBManager-Pool und PostgresPushHub...")
    application.state.db_manager = db_manager
    application.state.extractor = db_manager
    application.state.push_hub = push_hub
    await db_manager.connect()
    await push_hub.start()
    try:
        yield
    finally:
        # Beim Herunterfahren erst Push-Listener stoppen, dann DB-Pool schließen
        logger.info("Fahre PostgresPushHub und NexusDBManager-Pool herunter...")
        await push_hub.stop()
        await db_manager.close()


# FastAPI-Hauptanwendung inklusive Lebenszyklus-Hook initialisieren
app = FastAPI(
    title="NEXUSLIVE – IT-Campus 42 Info-Terminal",
    lifespan=lifespan,
)

# Statische Dateien unter /static einhängen und Monitor- sowie Admin-Router registrieren
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(monitor_api_router)
app.include_router(admin_api_router)


# Exception-Handler für nicht gefundene Datensätze (HTTP 404)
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


# Exception-Handler für fachliche Validierungsfehler (HTTP 400)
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


# Exception-Handler für Ausfälle oder Fehler der PostgreSQL-Datenbank (HTTP 503)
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


# SSE-Endpunkt für Live-Updates an verbundene Browser-Clients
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


# HTML-Endpunkt für die öffentliche Kiosk-Ansicht des Flur-Monitors
@app.get("/", response_class=HTMLResponse)
async def monitor_view(request: Request) -> HTMLResponse:
    """Rendert die Kiosk-Oberfläche des Flur-Monitors aus dem Jinja2-Template."""
    return templates.TemplateResponse(request=request, name="monitor.html", context={})


# HTML-Endpunkt für das Admin-Dashboard zur Pflege von Modulen und Hinweisen
@app.get("/admin", response_class=HTMLResponse)
async def admin_view(request: Request) -> HTMLResponse:
    """Rendert das Admin-Dashboard zur Verwaltung von Modulen und statischen Einträgen."""
    return templates.TemplateResponse(request=request, name="admin.html", context={})
