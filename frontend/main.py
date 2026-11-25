import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from push.listener import PostgresPushHub

# 1. Logging konfigurieren (sichtbar über 'docker compose logs frontend')
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("frontend.main")

# 2. Zentrale Push-Hub-Instanz erzeugen (verwaltet DB-LISTEN & Browser-Queues)
push_hub = PostgresPushHub()


# 3. FastAPI Lifespan: Startet und stoppt den Hintergrund-Listener sauber mit dem Server
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Starte Frontend-Server und PostgresPushHub...")
    await push_hub.start()
    yield
    logger.info("Fahre Frontend-Server und PostgresPushHub herunter...")
    await push_hub.stop()


# 4. FastAPI-Anwendung initialisieren
app = FastAPI(
    title="Info-Terminal Frontend & Realtime Push Engine",
    lifespan=lifespan,
)

# 5. Statische Dateien (JS/CSS) unter /static bereitstellen (inkl. sse_client.js)
app.mount("/static", StaticFiles(directory="static", check_dir=False), name="static")


# 6. Dein Echtzeit-SSE-Endpunkt für den Flur-Monitor (/events)
@app.get("/events")
async def sse_events() -> StreamingResponse:
    return StreamingResponse(
        push_hub.subscribe(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Verhindert Zwischenspeichern in NGINX
        },
    )


# 7. Basis-Routen als Platzhalter für Person 5 (inkl. Live-SSE-Testseite auf /)
@app.get("/", response_class=HTMLResponse)
async def monitor_placeholder() -> str:
    return """
    <!DOCTYPE html>
    <html lang="de">
    <head>
        <meta charset="UTF-8">
        <title>Info-Terminal – SSE Live-Test</title>
        <script src="/static/js/sse_client.js"></script>
    </head>
    <body style="font-family: sans-serif; background: #111; color: #eee; padding: 2rem;">
        <h1>Info-Terminal (Platzhalter für Person 5)</h1>
        <p>Status SSE-Stream (<code>/events</code>): <strong id="status">Verbinde...</strong></p>
        <h3>Empfangene Echtzeit-Events:</h3>
        <pre id="log" style="background: #222; padding: 1rem; border-radius: 6px;"></pre>

        <script>
            const statusEl = document.getElementById("status");
            const logEl = document.getElementById("log");

            function appendLog(type, data) {
                logEl.textContent = `[${new Date().toLocaleTimeString()}] ${type}: ${JSON.stringify(data)}\\n` + logEl.textContent;
            }

            const sse = new TerminalSSEClient("/events", {
                onConnectionChange: (connected) => {
                    statusEl.textContent = connected ? "Verbunden (Live)" : "Getrennt (Reconnect...)";
                    statusEl.style.color = connected ? "#4ade80" : "#f87171";
                },
                onDataUpdated: (payload) => appendLog("data_updated", payload),
                onConfigUpdated: (payload) => appendLog("config_updated", payload),
                onStaticUpdated: (payload) => appendLog("static_updated", payload),
            });
            sse.connect();
        </script>
    </body>
    </html>
    """


@app.get("/admin", response_class=HTMLResponse)
async def admin_placeholder() -> str:
    return "<h1>Admin-Dashboard (Platzhalter für Person 5)</h1>"