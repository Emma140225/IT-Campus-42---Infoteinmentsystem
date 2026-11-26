# protocols.py
# @SvSe

from __future__ import annotations

from typing import Protocol

from .models import (
    HistoricalSlotRecord,
    ModuleConfigRecord,
    ModuleConfigUpdate,
    MonitorTileRecord,
    StaticEntryCreate,
    StaticEntryRecord,
    StaticEntryUpdate,
)


class DataExtractorProtocol(Protocol):
    # Schnittstellenvertrag für den Datenzugriff des Frontends (Monitor & Admin)

    async def connect(self) -> None: ...
    async def close(self) -> None: ...
    async def get_active_tiles(self) -> list[MonitorTileRecord]: ...
    async def get_module_history(self, module_name: str) -> list[HistoricalSlotRecord]: ...
    async def get_all_modules(self) -> list[ModuleConfigRecord]: ...
    async def update_module_config(
        self,
        module_name: str,
        update_data: ModuleConfigUpdate,
    ) -> ModuleConfigRecord: ...
    async def get_active_static_entries(self) -> list[StaticEntryRecord]: ...
    async def get_all_static_entries(self) -> list[StaticEntryRecord]: ...
    async def create_static_entry(self, entry_data: StaticEntryCreate) -> StaticEntryRecord: ...
    async def update_static_entry(
        self,
        entry_id: int,
        update_data: StaticEntryUpdate,
    ) -> StaticEntryRecord: ...
    async def delete_static_entry(self, entry_id: int) -> None: ...
