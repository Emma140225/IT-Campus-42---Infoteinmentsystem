# Team-Checkliste: Code- & Schnittstellen-Audit (25.11.2026)

**Branch:** `dev` (Stand: `4d99164`, geprüft um 20:40 Uhr)  
Diese Checkliste fasst alle kritischen Fehler, Warnungen und offenen Team-Abstimmungen aus dem Schnittstellen-Audit zusammen. Bereits umgesetzte Punkte sind mit `[x]` markiert.

---

## 0. Gemeinsame Team-Entscheidungen (vorab klären)

- [x] **DB-Benutzernamen vereinheitlichen** *(erledigt in `973faa3`)*: [.env.example](.env.example#L11-L14) nutzt jetzt einheitlich `DB_BACKEND_USER=backend_writer` und `DB_FRONTEND_USER=frontend_app` gemäß [CONTRACTS.md](CONTRACTS.md#L29) und [db/03-roles.sh](db/03-roles.sh#L8-L12).
- [ ] **Einheitliche `module_name`-Keys festlegen:** Entscheiden, ob [db/02-seed.sql](db/02-seed.sql) an die Backend-Module (`NINA`, `weather`) angepasst wird oder die Module an `02-seed.sql` (`Bundeswarndienst`, `Wetter`), damit keine doppelten „Geister-Kacheln“ entstehen.
- [ ] **HTTPS-Port `9696` klären:** Entscheiden, ob ein SSL-Serverblock mit Zertifikat in [nginx/nginx.conf](nginx/nginx.conf) ergänzt oder Port `9696:9696` vorerst aus [docker-compose.yml](docker-compose.yml#L51-L53) und [CONTRACTS.md](CONTRACTS.md#L16) entfernt wird.
- [ ] **JSONB-Vertrag abgleichen:** [CONTRACTS.md](CONTRACTS.md#L48-L53) und [db/02-seed.sql](db/02-seed.sql) langfristig an das produktive Pydantic-Schema aus [backend/core/models.py](backend/core/models.py) angleichen *(kurzfristig bereits durch `frontend/core/payload_normalizer.py` abgefedert)*.

---

## 1. Infrastruktur, NGINX, Datenbank & Push-Engine (`@EPaulus`)

### Kritisch
- [ ] **NGINX SSE-Konfiguration korrigieren** ([nginx/nginx.conf](nginx/nginx.conf#L15-L23)): `chunked_transfer_encoding off;` entfernen (stört HTTP/1.1-SSE-Streaming), `location /events` auf exaktes `location = /events` umstellen und die Proxy-Header (`Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto`) aus `location /` übernehmen.
- [ ] **NGINX Port `9696` klären/umsetzen** ([nginx/nginx.conf](nginx/nginx.conf#L1-L3), [docker-compose.yml](docker-compose.yml#L51-L53)): Entweder `listen 9696 ssl;` einrichten oder Port-Mapping `9696:9696` vorerst entfernen.
- [ ] **DBManager-Methodenname mit Backend abstimmen** ([backend/core/db_manager.py](backend/core/db_manager.py#L84)): Entweder `backend/main.py` auf `db.save_module_data` umstellen oder optional einen Alias `upsert_module_data = save_module_data` im `DBManager` anbieten.

### Warnungen & Härtung
- [x] **`.env.example` & DB-Dateinamen bereinigen** *(erledigt in `973faa3`, `7d87471`)*: `DB_BACKEND_USER`/`DB_FRONTEND_USER` korrigiert, `db/01-init.sql`, `db/02-seed.sql`, `db/03-roles.sh` einheitlich benannt und in [docker-compose.yml](docker-compose.yml#L23-L25) gemountet.
- [ ] **Dateinamen in `CONTRACTS.md` nachziehen** ([CONTRACTS.md](CONTRACTS.md#L21-L22), [L41](CONTRACTS.md#L41)): `./db/init.sql` → `./db/01-init.sql` und `./db/seed.sql` → `./db/02-seed.sql` aktualisieren (`./db/03-roles.sh` in Zeile 23 stimmt bereits).
- [ ] **Ausführungsrecht für `db/03-roles.sh` setzen** ([db/03-roles.sh](db/03-roles.sh)): Aktuell `0644` (nicht ausführbar) – per `git update-index --chmod=+x db/03-roles.sh` ausführbar machen, damit der PostgreSQL-Entrypoint das Skript direkt ausführt statt zu sourcen.
- [ ] **URL-Encoding im DSN ergänzen** ([backend/core/db_manager.py](backend/core/db_manager.py#L45) & [frontend/push/listener.py](frontend/push/listener.py#L39)): `urllib.parse.quote_plus()` für `user` und `password` verwenden, damit Sonderzeichen im Passwort keine Verbindungsfehler auslösen.
- [ ] **SSE-Event-Vertrag korrigieren** ([frontend/push/event_contract.py](frontend/push/event_contract.py#L14-L18)): In `DataUpdatedEvent` `modules: str` → `module: str` (Singular) und `slot: str` → `slot: int` ändern, passend zu [db/01-init.sql](db/01-init.sql#L94-L99).
- [ ] **Reconnect-Keepalive & Wildcard-Event im PushHub prüfen** ([frontend/push/listener.py](frontend/push/listener.py#L77-L89)): Periodischen DB-Ping (z. B. `SELECT 1`) gegen TCP-Half-Open ergänzen und das Reconnect-Event `{"module": "*"}` in [CONTRACTS.md](CONTRACTS.md#L57-L61) dokumentieren.
- [ ] **SSE-Client härten** ([frontend/static/js/sse_client.js](frontend/static/js/sse_client.js#L19-L58)): `reconnectTimer` speichern und vor jedem neuen `setTimeout` per `clearTimeout` löschen, `disconnect()` ergänzen und `JSON.parse(event.data)` in `try/catch` kapseln.
- [ ] **Fehlerbehandlung im `DBManager` vervollständigen** ([backend/core/db_manager.py](backend/core/db_manager.py#L109-L125)): `psycopg.Error` allgemein behandeln, `set_module_active()` absichern (`cur.rowcount == 0` prüfen) und veralteten Skelett-Docstring in Zeile 22 entfernen.

---

## 2. Backend Core, JobManager & API-Module (`@M.Volkmer`)

### Kritisch
- [ ] **Backend-Speicher-Callback reparieren** ([backend/main.py](backend/main.py#L36-L38)): `db.connect()` aufrufen und `db.save_module_data` statt `db.upsert_module_data` zurückgeben (aktuell fällt das Backend wegen `AttributeError` still in den Dry-Run-Modus und schreibt nicht in PostgreSQL).

### Warnungen & Härtung
- [ ] **Null- & Listen-Guards in `JokeModule`** ([backend/modules/joke_module.py](backend/modules/joke_module.py#L33-L38)): Leere Liste `[]` und `"text": null` abfangen, damit weder `AttributeError` noch `TypeError` in `html.unescape()` auftreten.
- [ ] **Null-Guards in `QuoteModule`** ([backend/modules/quote_module.py](backend/modules/quote_module.py#L32-L34)): `"quote": null` und `"authorName": null` mit `or`-Fallback absichern.
- [ ] **Null-Guards in `BundeswarndienstModule`** ([backend/modules/nina_module.py](backend/modules/nina_module.py#L54-L78)): `(w.get("i18nTitle") or {}).get("de", ...)` und `info_list[0].get("description") or ""` absichern.
- [ ] **Zeit-Fallback & Fehlerbehandlung in `VGNModule`** ([backend/modules/vgn_module.py](backend/modules/vgn_module.py#L51-L64)): Planzeit `AbfahrtszeitSoll` als Fallback nutzen, wenn `AbfahrtszeitIst` fehlt; `datetime.fromisoformat()` mit `try/except ValueError` absichern; leeres `[]`-Präfix bei leerem `Produkt` verhindern.
- [ ] **Zeitzone & Duplikatschutz im `JobManager`** ([backend/core/job_manager.py](backend/core/job_manager.py#L27-L44)): `BackgroundScheduler(timezone="Europe/Berlin")` setzen (sonst läuft `06:00` im Docker-Container in UTC), `daily_time`-Format validieren und doppelte Einträge in `self.modules` bei Mehrfach-Registrierung verhindern.
- [ ] **Admin-Konfiguration (`is_active`, `poll_interval_sec`) perspektivisch berücksichtigen** ([backend/main.py](backend/main.py), [backend/core/job_manager.py](backend/core/job_manager.py)): Abstimmen, ob Änderungen aus `/admin` über `DBManager.get_active_modules_config()` ins Polling übernommen werden sollen.

---

## 3. Backend-Module: Wetter, RSS & Static (`@K.Tschuertz`)

### Kritisch
- [ ] **Relative Imports in allen 3 Modulen reparieren:**
  - [backend/modules/rss_module.py](backend/modules/rss_module.py#L7-L8): `from .base_api_module` / `from .models` → `from core.base_api_module` / `from core.models`
  - [backend/modules/static_module.py](backend/modules/static_module.py#L9-L10): `from .base_api_module` / `from .models` → `from core.base_api_module` / `from core.models`
  - [backend/modules/weather_module.py](backend/modules/weather_module.py#L7-L8): `from .base_api_module` / `from .models` → `from core.base_api_module` / `from core.models`
- [x] **Package-Datei anlegen** *(erledigt in `71d5f52`)*: [backend/modules/\_\_init\_\_.py](backend/modules/__init__.py) wurde erstellt.

### Warnungen & offene Umsetzung
- [ ] **Feldname & Gültigkeitsprüfung in `StaticModule` korrigieren** ([backend/modules/static_module.py](backend/modules/static_module.py#L27-L38)): DB-Spalte `"content"` (statt nur `"text"`) lesen, `_is_valid()` gegen `is_active`, `valid_from`, `valid_until` prüfen und Kategorien mit dem DB-Constraint (`birthday`, `announcement`, `info`) aus [db/01-init.sql](db/01-init.sql#L35-L36) abstimmen.
- [ ] **API-Logik fertigstellen & in `backend/main.py` aktivieren:** Open-Meteo-Abfrage in [weather_module.py](backend/modules/weather_module.py#L24-L30) und XML/RSS-Parsing in [rss_module.py](backend/modules/rss_module.py#L23-L26) implementieren und anschließend in [backend/main.py](backend/main.py#L99-L104) registrieren.

---

## 4. Frontend, DataExtractor & Admin-UI (`@S.Semmler` / Frontend-Team)

### Kritisch
- [ ] **`FrontendDataExtractor` in `frontend/main.py` einbinden** ([frontend/main.py](frontend/main.py#L23-L30)): `extractor = FrontendDataExtractor()` im `lifespan` verbinden (`connect()`) und beim Shutdown sauber schließen (`close()`).
- [ ] **Daten- & Admin-REST-Endpunkte implementieren** ([frontend/main.py](frontend/main.py#L56-L99)):
  - `GET /api/tiles` und `GET /api/static-entries` für den Flur-Monitor (`/`)
  - `GET /api/admin/modules`, `PATCH /api/admin/modules/{module_name}` sowie CRUD für `/api/admin/static-entries` für das Admin-Dashboard (`/admin`)
  - Exception Handler für `RecordNotFoundError` (`404`), `ValueError` (`400`/`422`) und `DatabaseConnectionError` (`503`)
- [ ] **Monitor- & Admin-UI anbinden:** Platzhalter-HTML in [frontend/main.py](frontend/main.py#L57-L99) durch das echte Frontend ersetzen und im JS `fetch()`-Aufrufe mit sauberem Fehler-/Leer-Handling sowie gezielten Updates statt `window.location.reload()` in `sse_client.js` verknüpfen.

### Warnungen & Härtung
- [ ] **Absoluten `StaticFiles`-Pfad nutzen** ([frontend/main.py](frontend/main.py#L39)): `Path(__file__).resolve().parent / "static"` statt relativem `"static"`.
- [ ] **Leeren Port in `DatabaseConfig` abfangen** ([frontend/core/config.py](frontend/core/config.py#L36)): `os.getenv("POSTGRES_PORT", "5432").strip() or "5432"`.
- [ ] **Edge-Cases im `FrontendDataExtractor` härten** ([frontend/data_extractor.py](frontend/data_extractor.py#L106-L115), [L198-L218](frontend/data_extractor.py#L198-L218)):
  - In `get_module_history()` ungültige Einzel-Slots (`PayloadValidationError`) wie in `get_active_tiles()` überspringen/loggen.
  - In `update_static_entry()` prüfen, dass `valid_until` nicht vor `valid_from` liegt.

---

## 5. Repo-Hygiene & End-to-End-Abnahme (Alle)

- [x] **Unbenötigte `.gitkeep`-Dateien entfernen** *(erledigt in `7d87471`)*.
- [ ] **`.gitignore` weiter vervollständigen** ([.gitignore](.gitignore)): `__pycache__/` ist bereits ergänzt (`7d87471`); zusätzlich noch `*.py[cod]`, `.pytest_cache/`, `.mypy_cache/`, `.DS_Store` aufnehmen.
- [ ] **Bereits eingecheckte `.pyc`-Binärdateien aus Git entfernen:** Die 10 weiterhin getrackten Dateien unter `backend/**/__pycache__/*.cpython-313.pyc` per `git rm -r --cached backend/core/__pycache__ backend/modules/__pycache__ backend/tests/__pycache__` aus dem Index entfernen (`.gitignore` greift erst danach).
- [ ] **Veraltete Kommentare & Testzeilen bereinigen:** [frontend/Dockerfile](frontend/Dockerfile#L18-L19), [backend/Dockerfile](backend/Dockerfile#L17) und Testzeilen in [README.md](README.md#L23-L24) aufräumen.
- [ ] **End-to-End-Test mit `docker compose up --build`:**
  - [ ] Backend schreibt reale Daten (`VGN`, `NINA`, `WITZ`, `ZITAT`) in PostgreSQL (kein `DRY-RUN`-Log mehr).
  - [ ] `http://localhost:6969/events` liefert Live-Events ohne NGINX-Buffering.
  - [ ] Monitor (`/`) zeigt alle aktiven Kacheln ohne Geister-Duplikate an.
  - [ ] Änderungen im Admin-Panel (`/admin`) lösen sofort ein SSE-Update auf dem Monitor aus.
