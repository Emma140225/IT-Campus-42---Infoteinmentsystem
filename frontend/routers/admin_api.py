# admin_api.py
# @SvSe

# Imports für FastAPI-Router, Datenmodelle und Dependency Injection
from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from core.models import (
    CrisisConfigRecord,
    CrisisConfigUpdate,
    ModuleConfigRecord,
    ModuleConfigUpdate,
    RotationConfigPayload,
    StaticEntryCreate,
    StaticEntryRecord,
    StaticEntryUpdate,
)
from core.protocols import DataExtractorProtocol
from routers.dependencies import get_extractor

# API-Router für alle administrativen Endpunkte unter /api/admin
router = APIRouter(prefix="/api/admin", tags=["admin"])


# GET-Endpunkt zum Auflisten aller registrierten Module inklusive UI-Einstellungen
@router.get("/modules", response_model=list[ModuleConfigRecord])
async def list_all_modules(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> list[ModuleConfigRecord]:
    """Liefert alle registrierten Module inklusive Sichtbarkeit und Sortierung."""
    return await extractor.get_all_modules()


# PATCH-Endpunkt zum Aktualisieren der Einstellungen eines einzelnen Moduls
@router.patch("/modules/{module_name}", response_model=ModuleConfigRecord)
async def update_module(
    module_name: str,
    payload: ModuleConfigUpdate,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> ModuleConfigRecord:
    """Aktualisiert Konfigurationseigenschaften eines Moduls und löst den DB-Trigger aus."""
    return await extractor.update_module_config(module_name, payload)


# GET-Endpunkt zum Abrufen aller statischen Einträge für die Admin-Verwaltung
@router.get("/static-entries", response_model=list[StaticEntryRecord])
async def list_all_static_entries(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> list[StaticEntryRecord]:
    """Liefert alle statischen Einträge einschließlich inaktiver oder abgelaufener Datensätze."""
    return await extractor.get_all_static_entries()


# POST-Endpunkt zum Anlegen eines neuen statischen Hinweises oder Geburtstags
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


# PATCH-Endpunkt zum gezielten Bearbeiten eines bestehenden statischen Eintrags
@router.patch("/static-entries/{entry_id}", response_model=StaticEntryRecord)
async def update_static_entry(
    entry_id: int,
    payload: StaticEntryUpdate,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> StaticEntryRecord:
    """Aktualisiert einen bestehenden statischen Eintrag anhand seiner ID."""
    return await extractor.update_static_entry(entry_id, payload)


# DELETE-Endpunkt zum dauerhaften Entfernen eines statischen Eintrags
@router.delete("/static-entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_static_entry(
    entry_id: int,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> Response:
    """Löscht einen statischen Eintrag dauerhaft anhand seiner ID."""
    await extractor.delete_static_entry(entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# GET-Endpunkt zum Abrufen der aktuell konfigurierten Überschriften der 4 Monitor-Kacheln
@router.get("/tile-configs", response_model=dict[str, str])
async def get_tile_configs(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> dict[str, str]:
    """Liefert die konfigurierten Kachel-Überschriften."""
    return await extractor.get_tile_configs()


# PUT-Endpunkt zum Speichern neuer Kachel-Überschriften
@router.put("/tile-configs", response_model=dict[str, str])
async def update_tile_configs(
    payload: dict[str, str],
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> dict[str, str]:
    """Aktualisiert die Überschriften der 4 Kacheln."""
    return await extractor.update_tile_configs(payload)


# GET-Endpunkt zum Abrufen der globalen Krisen- und Eilmeldungs-Konfiguration
@router.get("/crisis-config", response_model=CrisisConfigRecord)
async def get_crisis_config(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> CrisisConfigRecord:
    """Liefert die aktuelle Krisen- und Eilmeldungs-Konfiguration."""
    return await extractor.get_crisis_config()


# PATCH-Endpunkt zum Aktualisieren der globalen Krisen- und Eilmeldungs-Konfiguration
@router.patch("/crisis-config", response_model=CrisisConfigRecord)
async def update_crisis_config(
    payload: CrisisConfigUpdate,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> CrisisConfigRecord:
    """Aktualisiert die Krisen- und Eilmeldungs-Konfiguration."""
    return await extractor.update_crisis_config(payload)


# GET-Endpunkt zum Abrufen des Kachel-Wechsel-Intervalls
@router.get("/rotation-config", response_model=RotationConfigPayload)
async def get_rotation_config(
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> RotationConfigPayload:
    """Liefert das konfigurierte Wechsel-Intervall pro Kachel in Sekunden."""
    interval_sec = await extractor.get_rotation_interval_sec()
    return RotationConfigPayload(rotation_interval_sec=interval_sec)


# PUT-Endpunkt zum Speichern des Kachel-Wechsel-Intervalls
@router.put("/rotation-config", response_model=RotationConfigPayload)
async def update_rotation_config(
    payload: RotationConfigPayload,
    extractor: DataExtractorProtocol = Depends(get_extractor),
) -> RotationConfigPayload:
    """Speichert das neue Wechsel-Intervall pro Kachel und pusht es per SSE an die Monitore."""
    interval_sec = await extractor.update_rotation_interval_sec(payload.rotation_interval_sec)
    return RotationConfigPayload(rotation_interval_sec=interval_sec)
