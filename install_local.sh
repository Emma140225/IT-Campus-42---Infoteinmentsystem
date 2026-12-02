#!/usr/bin/env bash
set -euo pipefail

# Lokales Installations- und Startskript fuer das IT-Campus-42 Info-Terminal.
# Richtet .env und TLS-Zertifikate ein und startet DB, Backend, Frontend und NGINX.

# Pfade und Standardwerte für die lokale Einrichtung
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="${PROJECT_ROOT}/.env"
ENV_EXAMPLE_FILE="${PROJECT_ROOT}/.env.example"
CERT_DIR="${PROJECT_ROOT}/nginx/certs"
SEED_FILE="${PROJECT_ROOT}/db/02-seed.sql"

RESET_DB=false
LOAD_SEED=false

# Zeigt die verfügbaren Kommandozeilen-Optionen an
usage() {
    cat <<EOF
Verwendung: $(basename "$0") [OPTIONEN]

Optionen:
  --seed    Spielt nach dem Start die Beispiel-Testdaten aus db/02-seed.sql ein
  --reset   Setzt Container und Datenbank-Volumes vor dem Start komplett zurueck
  -h, --help Zeigt diese Hilfe an
EOF
}

# Wertet die übergebenen Start-Flags (--seed, --reset, --help) aus
parse_arguments() {
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --seed)
                LOAD_SEED=true
                shift
                ;;
            --reset)
                RESET_DB=true
                shift
                ;;
            -h|--help)
                usage
                exit 0
                ;;
            *)
                echo "Unbekannte Option: $1" >&2
                usage >&2
                exit 1
                ;;
        esac
    done
}

# Prueft, ob Docker, Compose, OpenSSL und der Docker-Daemon einsatzbereit sind.
check_prerequisites() {
    for required_cmd in docker openssl; do
        if ! command -v "$required_cmd" >/dev/null 2>&1; then
            echo "Fehler: '$required_cmd' ist nicht installiert." >&2
            exit 1
        fi
    done

    if ! docker compose version >/dev/null 2>&1; then
        echo "Fehler: 'docker compose' ist nicht verfuegbar." >&2
        exit 1
    fi

    if ! docker info >/dev/null 2>&1; then
        echo "Fehler: Docker-Daemon laeuft nicht oder Benutzer hat keine Rechte." >&2
        echo "Hinweis: Pruefe 'sudo systemctl start docker'." >&2
        exit 1
    fi
}

# Erzeugt eine lokale .env mit zufaelligen, URL-sicheren Passwoertern (Hex).
ensure_env_file() {
    if [[ -f "$ENV_FILE" ]]; then
        echo "[1/4] .env ist bereits vorhanden (wird beibehalten)."
        return
    fi

    if [[ ! -f "$ENV_EXAMPLE_FILE" ]]; then
        echo "Fehler: Vorlage ${ENV_EXAMPLE_FILE} nicht gefunden." >&2
        exit 1
    fi

    local admin_password backend_password frontend_password
    admin_password="$(openssl rand -hex 16)"
    backend_password="$(openssl rand -hex 16)"
    frontend_password="$(openssl rand -hex 16)"

    sed \
        -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=${admin_password}/" \
        -e "s/^DB_BACKEND_PASSWORD=.*/DB_BACKEND_PASSWORD=${backend_password}/" \
        -e "s/^DB_FRONTEND_PASSWORD=.*/DB_FRONTEND_PASSWORD=${frontend_password}/" \
        "$ENV_EXAMPLE_FILE" > "$ENV_FILE"

    chmod 600 "$ENV_FILE"
    echo "[1/4] Lokale .env mit zufaelligen Passwoertern erstellt."
}

# Erzeugt ein selbstsigniertes lokales Zertifikat fuer NGINX (Port 9696).
ensure_tls_certificates() {
    if [[ -f "${CERT_DIR}/cert.pem" && -f "${CERT_DIR}/key.pem" ]]; then
        echo "[2/4] TLS-Zertifikate unter nginx/certs/ sind bereits vorhanden."
        return
    fi

    mkdir -p "$CERT_DIR"
    openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
        -keyout "${CERT_DIR}/key.pem" \
        -out "${CERT_DIR}/cert.pem" \
        -subj "/CN=localhost" \
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
        >/dev/null 2>&1

    chmod 600 "${CERT_DIR}/key.pem"
    echo "[2/4] Selbstsigniertes TLS-Zertifikat fuer localhost erstellt."
}

# Startet alle vier Container (DB, Backend, Frontend, NGINX) ueber Docker Compose.
start_stack() {
    cd "$PROJECT_ROOT"

    if [[ "$RESET_DB" == true ]]; then
        echo "[3/4] Setze bestehende Container und Datenbank-Volumes zurueck..."
        docker compose down -v
    fi

    echo "[3/4] Baue und starte Container (db, backend, frontend, nginx)..."
    docker compose up -d --build
}

# Wartet, bis PostgreSQL Verbindungen entgegennimmt.
wait_for_database() {
    local db_user db_name
    db_user="$(grep -E '^POSTGRES_USER=' "$ENV_FILE" | cut -d= -f2-)"
    db_name="$(grep -E '^POSTGRES_DB=' "$ENV_FILE" | cut -d= -f2-)"

    echo "[4/4] Warte auf Bereitschaft der PostgreSQL-Datenbank..."
    for _ in $(seq 1 30); do
        if docker compose exec -T db pg_isready -U "$db_user" -d "$db_name" >/dev/null 2>&1; then
            echo "      Datenbank '${db_name}' ist bereit."
            return
        fi
        sleep 1
    done

    echo "Fehler: Datenbank wurde innerhalb von 30 Sekunden nicht bereit." >&2
    docker compose logs --tail=30 db >&2
    exit 1
}

# Laedt optional die Beispiel-Testdaten aus db/02-seed.sql in die laufende DB.
load_seed_data() {
    if [[ "$LOAD_SEED" != true ]]; then
        return
    fi

    if [[ ! -f "$SEED_FILE" ]]; then
        echo "Warnung: Seed-Datei ${SEED_FILE} nicht gefunden." >&2
        return
    fi

    local db_user db_name
    db_user="$(grep -E '^POSTGRES_USER=' "$ENV_FILE" | cut -d= -f2-)"
    db_name="$(grep -E '^POSTGRES_DB=' "$ENV_FILE" | cut -d= -f2-)"

    echo "      Spiele Testdaten aus db/02-seed.sql ein..."
    docker compose exec -T db psql -v ON_ERROR_STOP=1 -U "$db_user" -d "$db_name" < "$SEED_FILE" >/dev/null
    echo "      Testdaten erfolgreich eingespielt."
}

# Gibt nach dem Start die erreichbaren URLs und hilfreiche Befehle aus
print_status_summary() {
    echo ""
    docker compose ps
    echo ""
    echo "Lokale Umgebung laeuft:"
    echo "  Flur-Monitor:    https://localhost:9696/"
    echo "  Admin-Dashboard: https://localhost:9696/admin"
    echo "  Monitor-JSON:    https://localhost:9696/api/monitor-data"
    echo "  HTTP-Redirect:   http://localhost:6969/ -> https://localhost:9696/"
    echo ""
    echo "Nuetzliche Befehle:"
    echo "  Logs ansehen:    docker compose logs -f"
    echo "  Stoppen:         docker compose down"
    echo "  DB neu aufsetzen: ./install_local.sh --reset --seed"
}

# Hauptablauf: Voraussetzungen prüfen, Konfiguration vorbereiten, Stack starten
main() {
    parse_arguments "$@"
    check_prerequisites
    ensure_env_file
    ensure_tls_certificates
    start_stack
    wait_for_database
    load_seed_data
    print_status_summary
}

main "$@"
