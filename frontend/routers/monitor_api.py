# monitor_api.py
# @SvSe

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from core.models import CrisisConfigRecord, MonitorTileRecord, StaticEntryRecord
from core.protocols import DataExtractorProtocol
from routers.dependencies import get_extractor

router = APIRouter(prefix="/api", tags=["monitor"])


class MonitorDataResponse(BaseModel):
    """Kombinierte Antwort mit aktiven Kacheln, statischen Einträgen, Kachel-Überschriften und Krisen-Konfiguration."""

    tiles: list[MonitorTileRecord]
    static_entries: list[StaticEntryRecord]
    tile_configs: dict[str, str] = Field(default_factory=dict)
    crisis_config: CrisisConfigRecord = Field(default_factory=CrisisConfigRecord)


@router.get("/tiles", response_model=list[MonitorTileRecord])
async def list_active_tiles(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> list[MonitorTileRecord]:
    """Liefert alle aktiven Monitor-Kacheln in der konfigurierten Anzeigereihenfolge."""
    return await extractor.get_active_tiles()


@router.get("/static-entries", response_model=list[StaticEntryRecord])
async def list_active_static_entries(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> list[StaticEntryRecord]:
    """Liefert alle aktuell gültigen und aktiven statischen Einträge für den Monitor."""
    return await extractor.get_active_static_entries()


@router.get("/monitor-data", response_model=MonitorDataResponse)
async def get_monitor_data(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> MonitorDataResponse:
    """Liefert aktive Kacheln, statische Einträge und Kachel-Überschriften gebündelt für den Flur-Monitor."""
    tiles = await extractor.get_active_tiles()
    static_entries = await extractor.get_active_static_entries()
    tile_configs = await extractor.get_tile_configs()
    crisis_config = await extractor.get_crisis_config()
    return MonitorDataResponse(
        tiles=tiles,
        static_entries=static_entries,
        tile_configs=tile_configs,
        crisis_config=crisis_config,
    )
