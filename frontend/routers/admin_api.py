# admin_api.py
# @SvSe

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from core.models import (
    CrisisConfigRecord,
    CrisisConfigUpdate,
    ModuleConfigRecord,
    ModuleConfigUpdate,
    StaticEntryCreate,
    StaticEntryRecord,
    StaticEntryUpdate,
)
from core.protocols import DataExtractorProtocol
from routers.dependencies import get_extractor

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/modules", response_model=list[ModuleConfigRecord])
async def list_all_modules(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> list[ModuleConfigRecord]:
    """Liefert alle registrierten Module inklusive Sichtbarkeit und Sortierung."""
    return await extractor.get_all_modules()


@router.patch("/modules/{module_name}", response_model=ModuleConfigRecord)
async def update_module(
    module_name: str,
    payload: ModuleConfigUpdate,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> ModuleConfigRecord:
    """Aktualisiert Konfigurationseigenschaften eines Moduls und löst den DB-Trigger aus."""
    return await extractor.update_module_config(module_name, payload)


@router.get("/static-entries", response_model=list[StaticEntryRecord])
async def list_all_static_entries(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> list[StaticEntryRecord]:
    """Liefert alle statischen Einträge einschließlich inaktiver oder abgelaufener Datensätze."""
    return await extractor.get_all_static_entries()


@router.post(
    "/static-entries",
    response_model=StaticEntryRecord,
    status_code=status.HTTP_201_CREATED,
)
async def create_static_entry(
    payload: StaticEntryCreate,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> StaticEntryRecord:
    """Legt einen neuen statischen Hinweis oder Geburtstagseintrag an."""
    return await extractor.create_static_entry(payload)


@router.patch("/static-entries/{entry_id}", response_model=StaticEntryRecord)
async def update_static_entry(
    entry_id: int,
    payload: StaticEntryUpdate,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> StaticEntryRecord:
    """Aktualisiert einen bestehenden statischen Eintrag anhand seiner ID."""
    return await extractor.update_static_entry(entry_id, payload)


@router.delete("/static-entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_static_entry(
    entry_id: int,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> Response:
    """Löscht einen statischen Eintrag dauerhaft anhand seiner ID."""
    await extractor.delete_static_entry(entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/tile-configs", response_model=dict[str, str])
async def get_tile_configs(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> dict[str, str]:
    """Liefert die konfigurierten Kachel-Überschriften."""
    return await extractor.get_tile_configs()


@router.put("/tile-configs", response_model=dict[str, str])
async def update_tile_configs(
    payload: dict[str, str],
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> dict[str, str]:
    """Aktualisiert die Überschriften der 4 Kacheln."""
    return await extractor.update_tile_configs(payload)


@router.get("/crisis-config", response_model=CrisisConfigRecord)
async def get_crisis_config(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> CrisisConfigRecord:
    """Liefert die aktuelle Krisen- und Eilmeldungs-Konfiguration."""
    return await extractor.get_crisis_config()


@router.patch("/crisis-config", response_model=CrisisConfigRecord)
async def update_crisis_config(
    payload: CrisisConfigUpdate,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> CrisisConfigRecord:
    """Aktualisiert die Krisen- und Eilmeldungs-Konfiguration."""
    return await extractor.update_crisis_config(payload)
