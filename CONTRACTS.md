# Verbindliche Schnittstellen-Verträge (M1 – Setup-Freeze)

## 1. Docker-Infrastruktur, Container & Netzwerk-Topologie

### Netzwerk & Isolierung
- **Docker-Netzwerk:** `terminal-net` (Treiber: `bridge`, vollständig isoliert)
- **Interne DNS-Auflösung:** Alle Services sprechen sich innerhalb von `terminal-net` über ihre Service-Namen an (`backend`, `db`, `frontend`, `nginx`).
- **Sicherheitsregel:** Ausschließlich `nginx` veröffentlicht Ports auf dem Host-System. `backend`, `db` (Port `5432`) und `frontend` (Port `8000`) sind nach außen geschlossen.

### Übersicht der 4 Container (`docker-compose.yml`)
| Service-Name | Container-Name | Image / Build | Interne Ports | Externe Ports (Host) | Abhängigkeiten (`depends_on`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`backend`** | `terminal-backend` | Build aus `./backend` (`python:3.12-slim`) | Keine | Keine | `db` (`condition: service_healthy`) |
| **`db`** | `terminal-db` | `postgres:16-alpine` | `5432` (TCP) | Keine | Keine (Healthcheck: `pg_isready`) |
| **`frontend`** | `terminal-frontend` | Build aus `./frontend` (`python:3.12-slim`) | `8000` (HTTP) | Keine | `db` (`condition: service_healthy`) |
| **`nginx`** | `terminal-nginx` | `nginx:alpine` | `6969`, `9696` | `6969:6969` (HTTP)<br>`9696:9696` (HTTPS) | `frontend` |

### Volumes & Bind-Mounts
- **Persistentes Datenbank-Volume:** `postgres_data:/var/lib/postgresql/data` (speichert alle produktiven Modul- und Konfigurationsdaten dauerhaft auf dem Host).
- **Datenbank-Initialisierung (Read-Only):**
  - `./db/init.sql:/docker-entrypoint-initdb.d/01-init.sql:ro` (Tabellen, Ringpuffer-Funktion, Trigger, View)
  - `./db/seed.sql:/docker-entrypoint-initdb.d/02-seed.sql:ro` (Testdaten für alle 4 Layout-Typen)
  - `./db/03-roles.sh:/docker-entrypoint-initdb.d/03-roles.sh:ro` (DB-Benutzer & Rechte nach Minimalprinzip)
- **NGINX-Konfiguration (Read-Only):** `./nginx/nginx.conf:/etc/nginx/conf.d/default.conf:ro`

### Umgebungsvariablen (`.env` / `.env.example`)
Alle Container laden ihre Konfiguration über `env_file: .env`:
- **PostgreSQL Admin:** `POSTGRES_DB=infoterminal`, `POSTGRES_USER=terminal_admin`, `POSTGRES_PASSWORD`, `POSTGRES_HOST=db`, `POSTGRES_PORT=5432`
- **Getrennte App-Rollen:** `DB_BACKEND_USER=backend_writer`, `DB_BACKEND_PASSWORD`, `DB_FRONTEND_USER=frontend_app`, `DB_FRONTEND_PASSWORD`

---

## 2. NGINX Reverse-Proxy-Routing (`nginx/nginx.conf`)
- **Externe Einstiegspunkte (Host-Port `6969`):**
  - `http://localhost:6969/` → Flur-Monitor (`http://frontend:8000/`)
  - `http://localhost:6969/admin` → Admin-Dashboard (`http://frontend:8000/admin`)
  - `http://localhost:6969/events` → SSE Echtzeit-Stream (`http://frontend:8000/events` mit `proxy_buffering off`, `proxy_cache off`, `proxy_read_timeout 86400s`)

---

## 3. PostgreSQL-Vertrag (`db/init.sql`)
- **Schreiben (Backend / P3 & P4 via `DBManager`):** Ausschließlich über `SELECT upsert_module_data(module_name, display_title, payload::jsonb);` (verwaltet den 3er-Ringpuffer `slot` 0–2 atomar).
- **Lesen Monitor (Frontend / P5):** `SELECT * FROM v_active_monitor_tiles;`
- **Statische Inhalte:** Tabelle `static_entries` (`category` in `'birthday'`, `'announcement'`, `'info'`, gefiltert nach `is_active = TRUE` und `valid_from` / `valid_until`).

---

## 4. JSONB-Layout-Vertrag (`module_data.payload`)
Jedes Modul liefert im `payload` das Pflichtfeld `"layout"`:
- `"metric"`: `{"layout": "metric", "temperature": "...", "condition": "...", ...}`
- `"list"`: `{"layout": "list", "items": [{"title": "...", "subtitle": "..."}]}`
- `"alert"`: `{"layout": "alert", "severity": "Minor|Severe|Extreme", "headline": "...", "description": "..."}`
- `"key_value"`: `{"layout": "key_value", "entries": [{"key": "...", "value": "..."}]}`

---

## 5. Echtzeit-Event-Vertrag (`LISTEN / NOTIFY` Kanal: `terminal_updates`)
PostgreSQL sendet bei Änderungen eines dieser drei JSON-Events an `/events`:
- `{"event": "data_updated", "module": "<name>", "slot": 0, "timestamp": "<iso>"}`
- `{"event": "config_updated", "module": "<name>", "is_active": true}`
- `{"event": "static_updated", "id": 1}`