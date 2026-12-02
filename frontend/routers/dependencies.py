# dependencies.py
# @SvSe

# Imports für FastAPI-Request-Zugriff und die Datenbank-Schnittstellenprotokolle
from __future__ import annotations

from fastapi import Request

from core.protocols import DataExtractorProtocol, NexusDBManagerProtocol


# Dependency-Funktion, die den DB-Manager aus dem FastAPI-App-State bereitstellt
def get_db_manager(request: Request) -> NexusDBManagerProtocol:
    """Liefert den im FastAPI-App-State hinterlegten Nexus DBManager für Router-Endpunkte."""
    if hasattr(request.app.state, "db_manager"):
        return request.app.state.db_manager
    return request.app.state.extractor


# Rückwärtskompatibler Alias
get_extractor = get_db_manager
