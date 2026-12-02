# config.py
# @SvSe

# Zukunfts-Annotationen für Typ-Hinweise aktivieren und Standard-Module für Umgebungsvariablen, Dataclasses und URL-Encoding laden
from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import quote_plus


# Unveränderliche Konfigurationsklasse für die PostgreSQL-Verbindung
@dataclass(frozen=True, slots=True)
class DatabaseConfig:
    # PostgreSQL-Verbindungsdaten für den Frontend-Container aus der .env

    # Verbindungs- und Pool-Parameter mit Standardwerten
    host: str
    port: int
    database_name: str
    username: str
    password: str
    min_pool_size: int = 1
    max_pool_size: int = 8
    connection_timeout_seconds: float = 10.0

    # Prüft direkt nach dem Erstellen, ob Port, Pool-Größe und Timeout gültige Werte haben
    def __post_init__(self) -> None:
        # Port-Bereich (1–65535) validieren
        if not (1 <= self.port <= 65535):
            raise ValueError(f"Ungültiger PostgreSQL-Port: {self.port}")
        # Pool-Untergrenze und -Obergrenze gegeneinander prüfen
        if self.min_pool_size < 1 or self.max_pool_size < self.min_pool_size:
            raise ValueError("Pool-Grenzen ungültig: min_pool_size muss >= 1 und <= max_pool_size sein.")
        # Sicherstellen, dass ein positives Timeout gesetzt ist
        if self.connection_timeout_seconds <= 0:
            raise ValueError("connection_timeout_seconds muss größer als 0 sein.")

    # Klassenmethode zum Einlesen der Datenbank-Konfiguration aus Umgebungsvariablen
    @classmethod
    def from_environment(cls) -> DatabaseConfig:
        """Lädt die Zugangsdaten aus os.environ (bevorzugt DB_FRONTEND_USER)."""
        # Host, Port und Datenbankname mit Fallback-Werten auslesen
        host = os.getenv("POSTGRES_HOST", "db").strip() or "db"
        port_raw = os.getenv("POSTGRES_PORT", "5432").strip() or "5432"
        database_name = os.getenv("POSTGRES_DB", "infoterminal").strip() or "infoterminal"
        # Benutzername und Passwort bevorzugt aus den Frontend-spezifischen Variablen laden
        username = (
            os.getenv("DB_FRONTEND_USER")
            or os.getenv("POSTGRES_USER")
            or "frontend_app"
        ).strip()
        password = (
            os.getenv("DB_FRONTEND_PASSWORD")
            or os.getenv("POSTGRES_PASSWORD")
            or ""
        )

        # Neues DatabaseConfig-Objekt mit geparstem Port zurückgeben
        return cls(
            host=host,
            port=int(port_raw),
            database_name=database_name,
            username=username,
            password=password,
        )

    # Erzeugt aus den Einzelwerten den vollständigen PostgreSQL-Verbindungsstring (DSN)
    def build_dsn(self) -> str:
        # Baut den PostgreSQL-String inkl. URL-Encoding für Sonderzeichen im Passwort
        # Benutzername und Passwort URL-sicher kodieren
        encoded_user = quote_plus(self.username)
        encoded_password = quote_plus(self.password)
        # DSN im Format postgresql://user:pass@host:port/db zusammensetzen
        return (
            f"postgresql://{encoded_user}:{encoded_password}"
            f"@{self.host}:{self.port}/{self.database_name}"
        )
