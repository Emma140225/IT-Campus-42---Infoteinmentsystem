# monitor_api.py
# @SvSe

# Imports für FastAPI-Router, Pydantic-Modelle und Datenzugriffs-Dependencies
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from core.models import CrisisConfigRecord, MonitorTileRecord, StaticEntryRecord
from core.protocols import DataExtractorProtocol
from routers.dependencies import get_extractor

# API-Router für alle öffentlichen Lese-Endpunkte des Flur-Monitors unter /api
router = APIRouter(prefix="/api", tags=["monitor"])


# Antwortmodell für den gebündelten Abruf aller Monitor-Daten in einem Request
class MonitorDataResponse(BaseModel):
    """Kombinierte Antwort mit aktiven Kacheln, statischen Einträgen, Kachel-Überschriften und Krisen-Konfiguration."""

    tiles: list[MonitorTileRecord]
    static_entries: list[StaticEntryRecord]
    tile_configs: dict[str, str] = Field(default_factory=dict)
    rotation_interval_sec: int = 60
    crisis_config: CrisisConfigRecord = Field(default_factory=CrisisConfigRecord)


# GET-Endpunkt zum Abrufen aller derzeit aktiven Monitor-Kacheln
@router.get("/tiles", response_model=list[MonitorTileRecord])
async def list_active_tiles(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> list[MonitorTileRecord]:
    """Liefert alle aktiven Monitor-Kacheln in der konfigurierten Anzeigereihenfolge."""
    return await extractor.get_active_tiles()


# GET-Endpunkt zum Abrufen aller gültigen statischen Hinweise und Geburtstage
@router.get("/static-entries", response_model=list[StaticEntryRecord])
async def list_active_static_entries(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> list[StaticEntryRecord]:
    """Liefert alle aktuell gültigen und aktiven statischen Einträge für den Monitor."""
    return await extractor.get_active_static_entries()


# GET-Endpunkt für den vollständigen Initial- und Sync-Abruf der Monitor-Oberfläche
@router.get("/monitor-data", response_model=MonitorDataResponse)
async def get_monitor_data(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> MonitorDataResponse:
    """Liefert aktive Kacheln, statische Einträge und Kachel-Überschriften gebündelt für den Flur-Monitor."""
    # Alle benötigten Datenquellen nacheinander abfragen und im Antwortmodell bündeln
    tiles = await extractor.get_active_tiles()
    static_entries = await extractor.get_active_static_entries()
    tile_configs = await extractor.get_tile_configs()
    rotation_interval_sec = await extractor.get_rotation_interval_sec()
    crisis_config = await extractor.get_crisis_config()
    return MonitorDataResponse(
        tiles=tiles,
        static_entries=static_entries,
        tile_configs=tile_configs,
        rotation_interval_sec=rotation_interval_sec,
        crisis_config=crisis_config,
    )
