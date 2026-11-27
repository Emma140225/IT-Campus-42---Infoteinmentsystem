import json
import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import date, datetime
from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from data_extractor import FrontendDataExtractor
from push.listener import PostgresPushHub

# 1. Logging konfigurieren
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("frontend.main")

# 2. Push-Hub und FrontendDataExtractor initialisieren
push_hub = PostgresPushHub()
extractor = FrontendDataExtractor()


def _json_default(obj: Any) -> Any:
    """Serialisiert datetime- und date-Objekte aus den Dataclasses für JSON."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    raise TypeError(f"Objekt vom Typ {type(obj).__name__} ist nicht JSON-serialisierbar")


def _serialize_record(record: Any) -> dict[str, Any]:
    """Wandelt Pydantic-Models (v2/v1) oder Dicts sicher in ein Dictionary um."""
    if hasattr(record, "model_dump"):
        return record.model_dump()
    if hasattr(record, "dict"):
        return record.dict()
    if isinstance(record, dict):
        return record
    return vars(record)


async def build_monitor_payload() -> dict[str, Any]:
    """
    Holt alle aktiven Kacheln und gültigen statischen Einträge ausschließlich
    über den FrontendDataExtractor.
    """
    tiles = await extractor.get_active_tiles()
    static_entries = await extractor.get_active_static_entries()
    return {
        "tiles": [_serialize_record(tile) for tile in tiles],
        "static_entries": [_serialize_record(entry) for entry in static_entries],
    }


# 3. FastAPI Lifespan: Pool des Extractors & PostgresPushHub starten/stoppen
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Starte FrontendDataExtractor-Pool und PostgresPushHub...")
    await extractor.connect()
    await push_hub.start()
    yield
    logger.info("Fahre PostgresPushHub und FrontendDataExtractor-Pool herunter...")
    await push_hub.stop()
    await extractor.close()


# 4. FastAPI-Anwendung initialisieren
app = FastAPI(
    title="Info-Terminal Frontend & Realtime Push Engine",
    lifespan=lifespan,
)

# 5. Statische Dateien (JS/CSS) bereitstellen
app.mount("/static", StaticFiles(directory="static", check_dir=False), name="static")


# 6. Echtzeit-SSE-Endpunkt (/events)
@app.get("/events")
async def sse_events() -> StreamingResponse:
    return StreamingResponse(
        push_hub.event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# 7. JSON-Endpunkt für Live-Updates im Browser bei SSE-Events
@app.get("/api/monitor-data", response_class=JSONResponse)
async def api_monitor_data() -> JSONResponse:
    data = await build_monitor_payload()
    serialized = json.loads(json.dumps(data, default=_json_default))
    return JSONResponse(content=serialized)


# 8. Flur-Monitor (/): Rendert alle aktiven Module + static_entries dynamisch
@app.get("/", response_class=HTMLResponse)
async def monitor_view() -> str:
    initial_data = await build_monitor_payload()
    initial_json = json.dumps(
        initial_data,
        ensure_ascii=False,
        default=_json_default,
    ).replace("</", "<\\/")

    return f"""
    <!DOCTYPE html>
    <html lang="de">
    <head>
        <meta charset="UTF-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
        <title>Info-Terminal – IT_CAMPUS42</title>
        <script src="/static/js/sse_client.js"></script>
        <style>
            :root {{
                --bg: #0f172a;
                --card: #1e293b;
                --item: #334155;
                --text: #f8fafc;
                --muted: #cbd5e1;
                --accent: #38bdf8;
                --warn: #f59e0b;
                --danger: #ef4444;
                --ok: #4ade80;
            }}
            * {{
                box-sizing: border-box;
            }}
            body {{
                margin: 0;
                padding: 1.5rem 2rem;
                font-family: system-ui, -apple-system, sans-serif;
                background: var(--bg);
                color: var(--text);
            }}
            header {{
                display: flex;
                justify-content: space-between;
                align-items: center;
                padding-bottom: 1rem;
                margin-bottom: 1.5rem;
                border-bottom: 1px solid #334155;
            }}
            header h1 {{
                margin: 0;
                font-size: 1.6rem;
                letter-spacing: 0.02em;
            }}
            .meta-bar {{
                display: flex;
                gap: 1.5rem;
                align-items: center;
                font-size: 0.95rem;
                color: var(--muted);
            }}
            .grid {{
                display: grid;
                grid-template-columns: repeat(auto-fit, minmax(380px, 1fr));
                gap: 1.5rem;
                align-items: start;
            }}
            .tile {{
                background: var(--card);
                border-radius: 12px;
                padding: 1.25rem 1.5rem;
                box-shadow: 0 10px 25px rgba(0, 0, 0, 0.35);
                border-top: 4px solid var(--accent);
            }}
            .tile.layout-alert {{
                border-top-color: var(--danger);
                background: linear-gradient(180deg, rgba(239, 68, 68, 0.14) 0%, var(--card) 100%);
            }}
            .tile.module-static {{
                border-top-color: var(--warn);
            }}
            .tile-header {{
                display: flex;
                justify-content: space-between;
                align-items: baseline;
                gap: 0.5rem;
                margin-bottom: 1rem;
            }}
            .tile-header h2 {{
                margin: 0;
                font-size: 1.25rem;
            }}
            .tile-meta {{
                font-size: 0.78rem;
                color: var(--muted);
            }}

            /* Layout: list */
            .list-items {{
                display: grid;
                gap: 0.75rem;
            }}
            .list-item {{
                background: var(--item);
                padding: 0.85rem 1rem;
                border-radius: 8px;
            }}
            .list-item-top {{
                display: flex;
                align-items: center;
                gap: 0.6rem;
                margin-bottom: 0.3rem;
            }}
            .list-item h3 {{
                margin: 0;
                font-size: 1.05rem;
            }}
            .badge {{
                background: var(--accent);
                color: #0f172a;
                font-weight: 700;
                font-size: 0.72rem;
                padding: 0.18rem 0.48rem;
                border-radius: 4px;
                text-transform: uppercase;
                white-space: nowrap;
            }}
            .badge.fake-news {{
                background: var(--warn);
            }}
            .badge.birthday {{
                background: #a855f7;
                color: #fff;
            }}
            .badge.announcement {{
                background: var(--danger);
                color: #fff;
            }}
            .list-item p {{
                margin: 0.25rem 0 0;
                color: var(--muted);
                font-size: 0.94rem;
                line-height: 1.4;
            }}

            /* Layout: metric */
            .metric-box {{
                display: flex;
                align-items: baseline;
                gap: 0.75rem;
                margin: 0.5rem 0;
            }}
            .metric-value {{
                font-size: 2.75rem;
                font-weight: 800;
                color: var(--accent);
            }}
            .metric-unit {{
                font-size: 1.25rem;
                color: var(--muted);
            }}
            .metric-sub {{
                color: var(--muted);
                margin: 0.25rem 0 0;
            }}

            /* Layout: key_value */
            .kv-table {{
                width: 100%;
                border-collapse: collapse;
            }}
            .kv-table tr:not(:last-child) {{
                border-bottom: 1px solid #334155;
            }}
            .kv-table td {{
                padding: 0.55rem 0.25rem;
            }}
            .kv-table td:first-child {{
                color: var(--muted);
            }}
            .kv-table td:last-child {{
                text-align: right;
                font-weight: 600;
            }}

            /* Layout: alert */
            .alert-box {{
                background: rgba(239, 68, 68, 0.18);
                border: 1px solid rgba(239, 68, 68, 0.45);
                padding: 0.9rem 1rem;
                border-radius: 8px;
            }}
            .alert-box h3 {{
                margin: 0 0 0.4rem;
                color: #fca5a5;
            }}
            .alert-box p {{
                margin: 0;
                line-height: 1.45;
            }}

            pre.raw-payload {{
                background: #0f172a;
                padding: 0.75rem;
                border-radius: 6px;
                font-size: 0.82rem;
                overflow-x: auto;
                color: var(--muted);
                margin: 0;
            }}
            .tile-image {{
                margin-top: 0.65rem;
                max-width: 100%;
                max-height: 180px;
                border-radius: 6px;
                object-fit: cover;
            }}
            .empty {{
                color: var(--muted);
                font-style: italic;
            }}
        </style>
    </head>
    <body>
        <header>
            <h1>IT_CAMPUS42 – Info-Terminal</h1>
            <div class="meta-bar">
                <span id="clock">--:--:--</span>
                <span>Live-Stream: <strong id="status">Verbinde...</strong></span>
            </div>
        </header>

        <main id="dashboard-grid" class="grid"></main>

        <script>
            const INITIAL_DATA = {initial_json};
            const gridEl = document.getElementById("dashboard-grid");
            const statusEl = document.getElementById("status");
            const clockEl = document.getElementById("clock");

            function updateClock() {{
                clockEl.textContent = new Date().toLocaleTimeString("de-DE", {{
                    timeZone: "Europe/Berlin"
                }});
            }}
            setInterval(updateClock, 1000);
            updateClock();

            function escapeHtml(str) {{
                const div = document.createElement("div");
                div.textContent = str ?? "";
                return div.innerHTML;
            }}

            function formatLocalTime(isoStr) {{
                if (!isoStr) return "";
                const normalized = (isoStr.endsWith("Z") || isoStr.includes("+")) ? isoStr : isoStr + "Z";
                const d = new Date(normalized);
                return isNaN(d) ? "" : d.toLocaleTimeString("de-DE", {{
                    timeZone: "Europe/Berlin",
                    hour: "2-digit",
                    minute: "2-digit"
                }});
            }}

            function renderImage(url, version = "") {{
                if (!url) return "";
                const suffix = version ? `?v=${{encodeURIComponent(version)}}` : "";
                return `<img class="tile-image" src="${{escapeHtml(url)}}${{suffix}}" alt="" onerror="this.style.display='none'">`;
            }}

            function renderPayload(payload, fetchedAt) {{
                const layout = String(payload?.layout || "").toLowerCase();

                // 1. LIST-LAYOUT (VGN, RSS, StaticModule / Fake-News, Witze, Zitate)
                if (layout === "list" || Array.isArray(payload?.items)) {{
                    const items = payload.items || [];
                    if (items.length === 0) {{
                        return '<p class="empty">Keine aktuellen Einträge vorhanden.</p>';
                    }}
                    return `<div class="list-items">` + items.map(item => {{
                        const badge = String(item.badge || "").trim();
                        const badgeClass = badge.toLowerCase() === "fake news" ? "badge fake-news" : "badge";
                        return `
                            <article class="list-item">
                                <div class="list-item-top">
                                    ${{badge ? `<span class="${{badgeClass}}">${{escapeHtml(badge)}}</span>` : ""}}
                                    <h3>${{escapeHtml(item.primary || item.title || "")}}</h3>
                                </div>
                                ${{item.secondary || item.text ? `<p>${{escapeHtml(item.secondary || item.text)}}</p>` : ""}}
                                ${{renderImage(item.image_url, fetchedAt)}}
                            </article>
                        `;
                    }}).join("") + `</div>`;
                }}

                // 2. METRIC-LAYOUT (Wetter)
                if (layout === "metric" || payload?.value !== undefined) {{
                    return `
                        <div class="metric-box">
                            <span class="metric-value">${{escapeHtml(String(payload.value ?? "-"))}}</span>
                            ${{payload.unit ? `<span class="metric-unit">${{escapeHtml(String(payload.unit))}}</span>` : ""}}
                        </div>
                        ${{payload.subtitle || payload.description ? `<p class="metric-sub">${{escapeHtml(String(payload.subtitle || payload.description))}}</p>` : ""}}
                        ${{renderImage(payload.image_url, fetchedAt)}}
                    `;
                }}

                // 3. KEY-VALUE-LAYOUT
                if (layout === "key_value" || Array.isArray(payload?.rows) || Array.isArray(payload?.pairs)) {{
                    const rows = payload.rows || payload.pairs || [];
                    if (rows.length === 0) {{
                        return '<p class="empty">Keine Werte vorhanden.</p>';
                    }}
                    return `<table class="kv-table"><tbody>` + rows.map(r => `
                        <tr>
                            <td>${{escapeHtml(String(r.key ?? r.label ?? ""))}}</td>
                            <td>${{escapeHtml(String(r.value ?? ""))}}</td>
                        </tr>
                    `).join("") + `</tbody></table>`;
                }}

                // 4. ALERT-LAYOUT (BBK NINA)
                if (layout === "alert" || payload?.severity || payload?.headline) {{
                    const alerts = Array.isArray(payload.alerts) ? payload.alerts : [payload];
                    return alerts.map(a => `
                        <div class="alert-box">
                            <h3>${{escapeHtml(String(a.headline || a.title || "Warnmeldung"))}}</h3>
                            <p>${{escapeHtml(String(a.description || a.message || "Keine aktive Warnung."))}}</p>
                        </div>
                    `).join("");
                }}

                // 5. FALLBACK
                return `<pre class="raw-payload">${{escapeHtml(JSON.stringify(payload, null, 2))}}</pre>`;
            }}

            function renderDashboard(data) {{
                const tiles = data?.tiles || [];
                const staticEntries = data?.static_entries || [];
                const htmlParts = [];

                for (const tile of tiles) {{
                    const layout = String(tile.payload?.layout || "").toLowerCase();
                    const moduleClass = "module-" + String(tile.module_name || "").toLowerCase().replace(/[^a-z0-9_-]/g, "");
                    const updated = formatLocalTime(tile.fetched_at);

                    htmlParts.push(`
                        <section class="tile layout-${{escapeHtml(layout)}} ${{moduleClass}}">
                            <div class="tile-header">
                                <h2>${{escapeHtml(tile.display_title)}}</h2>
                                ${{updated ? `<span class="tile-meta">Stand: ${{updated}} Uhr</span>` : ""}}
                            </div>
                            ${{renderPayload(tile.payload, tile.fetched_at)}}
                        </section>
                    `);
                }}

                if (staticEntries.length > 0) {{
                    const categoryLabels = {{
                        birthday: "Geburtstag",
                        announcement: "Ankündigung",
                        info: "Hinweis"
                    }};
                    htmlParts.push(`
                        <section class="tile module-static">
                            <div class="tile-header">
                                <h2>Etagen-Hinweise & Geburtstage</h2>
                                <span class="tile-meta">${{staticEntries.length}} Einträge</span>
                            </div>
                            <div class="list-items">
                                ${{staticEntries.map(entry => `
                                    <article class="list-item">
                                        <div class="list-item-top">
                                            <span class="badge ${{escapeHtml(entry.category)}}">${{escapeHtml(categoryLabels[entry.category] || entry.category)}}</span>
                                            <h3>${{escapeHtml(entry.title || "")}}</h3>
                                        </div>
                                        ${{entry.content ? `<p>${{escapeHtml(entry.content)}}</p>` : ""}}
                                    </article>
                                `).join("")}}
                            </div>
                        </section>
                    `);
                }}

                if (htmlParts.length === 0) {{
                    gridEl.innerHTML = '<p class="empty">Aktuell sind keine aktiven Module mit Daten in der Datenbank vorhanden.</p>';
                }} else {{
                    gridEl.innerHTML = htmlParts.join("");
                }}
            }}

            async function refreshAllModules() {{
                try {{
                    const res = await fetch("/api/monitor-data");
                    if (!res.ok) return;
                    const data = await res.json();
                    renderDashboard(data);
                }} catch (err) {{
                    console.error("Fehler beim Nachladen der Monitor-Daten:", err);
                }}
            }}

            renderDashboard(INITIAL_DATA);

            const sse = new TerminalSSEClient("/events", {{
                onConnectionChange: (connected) => {{
                    statusEl.textContent = connected ? "Verbunden" : "Reconnect...";
                    statusEl.style.color = connected ? "var(--ok)" : "var(--danger)";
                }},
                onDataUpdated: () => refreshAllModules(),
                onConfigUpdated: () => refreshAllModules(),
                onStaticUpdated: () => refreshAllModules(),
            }});
            sse.connect();
        </script>
    </body>
    </html>
    """


@app.get("/admin", response_class=HTMLResponse)
async def admin_placeholder() -> str:
    return "<h1>Admin-Dashboard (Platzhalter für Person 5)</h1>"