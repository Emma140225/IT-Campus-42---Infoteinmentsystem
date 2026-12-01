# config.py
# @SvSe

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import quote_plus


@dataclass(frozen=True, slots=True)
class DatabaseConfig:
    # PostgreSQL-Verbindungsdaten für den Frontend-Container aus der .env

    host: str
    port: int
    database_name: str
    username: str
    password: str
    min_pool_size: int = 1
    max_pool_size: int = 8
    connection_timeout_seconds: float = 10.0

    def __post_init__(self) -> None:
        if not (1 <= self.port <= 65535):
            raise ValueError(f"Ungültiger PostgreSQL-Port: {self.port}")
        if self.min_pool_size < 1 or self.max_pool_size < self.min_pool_size:
            raise ValueError("Pool-Grenzen ungültig: min_pool_size muss >= 1 und <= max_pool_size sein.")
        if self.connection_timeout_seconds <= 0:
            raise ValueError("connection_timeout_seconds muss größer als 0 sein.")

    @classmethod
    def from_environment(cls) -> DatabaseConfig:
        """Lädt die Zugangsdaten aus os.environ (bevorzugt DB_FRONTEND_USER)."""
        host = os.getenv("POSTGRES_HOST", "db").strip() or "db"
        port_raw = os.getenv("POSTGRES_PORT", "5432").strip() or "5432"
        database_name = os.getenv("POSTGRES_DB", "infoterminal").strip() or "infoterminal"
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

        return cls(
            host=host,
            port=int(port_raw),
            database_name=database_name,
            username=username,
            password=password,
        )

    def build_dsn(self) -> str:
        # Baut den PostgreSQL-String inkl. URL-Encoding für Sonderzeichen im Passwort
        encoded_user = quote_plus(self.username)
        encoded_password = quote_plus(self.password)
        return (
            f"postgresql://{encoded_user}:{encoded_password}"
            f"@{self.host}:{self.port}/{self.database_name}"
        )
