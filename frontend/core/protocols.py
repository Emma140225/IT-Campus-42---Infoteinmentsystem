# protocols.py
# @SvSe

# Typ-Annotationen und benötigte Datenmodelle für das Datenbank-Interface importieren
from __future__ import annotations

from typing import Protocol

from .models import (
    CrisisConfigRecord,
    CrisisConfigUpdate,
    HistoricalSlotRecord,
    ModuleConfigRecord,
    ModuleConfigUpdate,
    MonitorTileRecord,
    StaticEntryCreate,
    StaticEntryRecord,
    StaticEntryUpdate,
)


# Protokoll-Klasse: Definiert alle Methoden, die ein DB-Manager (oder Test-Fake) bereitstellen muss
class NexusDBManagerProtocol(Protocol):
    # Schnittstellenvertrag für den Datenzugriff des Frontends (Monitor & Admin) via Nexus DBManager

    # Verbindungsaufbau und -abbau zum Datenbank-Pool
    async def connect(self) -> None: ...
    async def close(self) -> None: ...
    # Lesezugriffe für Monitor-Kacheln, Modul-Historie und Modul-Übersicht
    async def get_active_tiles(self) -> list[MonitorTileRecord]: ...
    async def get_module_history(self, module_name: str) -> list[HistoricalSlotRecord]: ...
    async def get_all_modules(self) -> list[ModuleConfigRecord]: ...
    # Aktualisieren einer Modul-Konfiguration über das Admin-Interface
    async def update_module_config(
        self,
        module_name: str,
        update_data: ModuleConfigUpdate,
    ) -> ModuleConfigRecord: ...
    # CRUD-Methoden für statische Einträge (Geburtstage, Hinweise, Ankündigungen)
    async def get_active_static_entries(self) -> list[StaticEntryRecord]: ...
    async def get_all_static_entries(self) -> list[StaticEntryRecord]: ...
    async def create_static_entry(self, entry_data: StaticEntryCreate) -> StaticEntryRecord: ...
    async def update_static_entry(
        self,
        entry_id: int,
        update_data: StaticEntryUpdate,
    ) -> StaticEntryRecord: ...
    async def delete_static_entry(self, entry_id: int) -> None: ...
    # Lesen und Speichern der Kachel-Überschriften und der globalen Krisen-Konfiguration
    async def get_tile_configs(self) -> dict[str, str]: ...
    async def update_tile_configs(self, configs: dict[str, str]) -> dict[str, str]: ...
    async def get_rotation_interval_sec(self) -> int: ...
    async def update_rotation_interval_sec(self, interval_sec: int) -> int: ...
    async def get_crisis_config(self) -> CrisisConfigRecord: ...
    async def update_crisis_config(self, update_data: CrisisConfigUpdate) -> CrisisConfigRecord: ...


# Rückwärtskompatibler Alias für den alten Protokollnamen
DataExtractorProtocol = NexusDBManagerProtocol
