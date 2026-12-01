# nexus_db_manager.py
# @SvSe
# Nexus DBManager: Asynchrone PostgreSQL-Datenbankverwaltung für NEXUSLIVE

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from datetime import date, datetime
from typing import Any, Mapping

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from core.config import DatabaseConfig
from core.models import (
    CrisisConfigRecord,
    CrisisConfigUpdate,
    DatabaseConnectionError,
    HistoricalSlotRecord,
    JsonObject,
    ModuleConfigRecord,
    ModuleConfigUpdate,
    MonitorTileRecord,
    NexusDBManagerError,
    PayloadValidationError,
    RecordNotFoundError,
    StaticEntryCategory,
    StaticEntryCreate,
    StaticEntryRecord,
    StaticEntryUpdate,
)
from core.payload_normalizer import normalize_module_payload
from core.ui_config_store import DEFAULT_TILE_CONFIGS, UIConfigStore

logger = logging.getLogger(__name__)

DbRow = Mapping[str, object]


class NexusDBManager:
    """
    Nexus DBManager – Asynchrone PostgreSQL-Datenzugriffsschicht für Monitor (/) und Admin (/admin).
    Nutzt psycopg-AsyncConnectionPool für das unveränderte PostgreSQL-Schema (db/01-init.sql)
    und speichert ergänzende UI-Konfigurationen (Kachel-Titel, Krisen-Ticker, Modul-Slots)
    über UIConfigStore.
    """

    def __init__(
        self,
        config: DatabaseConfig | None = None,
        ui_config_store: UIConfigStore | None = None,
        on_config_updated: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._config: DatabaseConfig = config or DatabaseConfig.from_environment()
        self._ui_store: UIConfigStore = ui_config_store or UIConfigStore()
        self._on_config_updated: Callable[[dict[str, Any]], None] | None = on_config_updated
        self._pool: AsyncConnectionPool | None = None

    async def connect(self) -> None:
        """Öffnet den asynchronen Datenbank-Pool beim Start von FastAPI."""
        if self._pool is not None:
            return

        pool = AsyncConnectionPool(
            conninfo=self._config.build_dsn(),
            min_size=self._config.min_pool_size,
            max_size=self._config.max_pool_size,
            timeout=self._config.connection_timeout_seconds,
            open=False,
            kwargs={"row_factory": dict_row},
        )
        try:
            await pool.open(wait=True, timeout=self._config.connection_timeout_seconds)
            self._pool = pool
            logger.info(
                "NexusDBManager Pool geöffnet (host=%s, db=%s).",
                self._config.host,
                self._config.database_name,
            )
        except Exception as exc:
            await pool.close()
            raise DatabaseConnectionError(
                f"PostgreSQL-Verbindungspool konnte nicht geöffnet werden: {exc}"
            ) from exc

    async def close(self) -> None:
        """Schließt alle offenen Pool-Verbindungen."""
        if self._pool is None:
            return
        await self._pool.close()
        self._pool = None
        logger.info("NexusDBManager Pool geschlossen.")

    async def _require_pool(self) -> AsyncConnectionPool:
        if self._pool is None:
            await self.connect()
        assert self._pool is not None
        return self._pool

    async def get_active_tiles(self) -> list[MonitorTileRecord]:
        """Liest alle aktiven Kacheln sortiert aus v_active_monitor_tiles."""
        query = """
            SELECT module_name, display_title, display_order, current_slot, payload, fetched_at
            FROM v_active_monitor_tiles;
        """
        rows = await self._fetch_all(query, ())
        tiles: list[MonitorTileRecord] = []

        for row in rows:
            try:
                tiles.append(self._map_monitor_tile_row(row))
            except PayloadValidationError as exc:
                # Defekte Einzel-Kachel überspringen, damit der restliche Monitor weiterläuft
                logger.warning("Überspringe ungültige Monitor-Kachel: %s", exc)

        return tiles

    async def get_module_history(self, module_name: str) -> list[HistoricalSlotRecord]:
        """Liest die letzten bis zu 3 Ringpuffer-Slots eines Moduls aus module_data."""
        query = """
            SELECT module_name, slot, payload, fetched_at
            FROM module_data
            WHERE module_name = %s
            ORDER BY fetched_at DESC, slot ASC;
        """
        rows = await self._fetch_all(query, (module_name,))
        history: list[HistoricalSlotRecord] = []

        for row in rows:
            try:
                history.append(self._map_historical_slot_row(row))
            except PayloadValidationError as exc:
                logger.warning(
                    "Überspringe ungültigen Ringpuffer-Slot für Modul '%s': %s",
                    module_name,
                    exc,
                )

        return history

    async def get_all_modules(self) -> list[ModuleConfigRecord]:
        """Liest alle registrierten Module aus modules für das Admin-Dashboard."""
        query = """
            SELECT module_name, display_title, is_active, display_order,
                   poll_interval_sec, current_slot, updated_at
            FROM modules
            ORDER BY display_order ASC, module_name ASC;
        """
        rows = await self._fetch_all(query, ())
        return [self._map_module_config_row(row) for row in rows]

    async def update_module_config(
        self,
        module_name: str,
        update_data: ModuleConfigUpdate,
    ) -> ModuleConfigRecord:
        """Aktualisiert Modul-Einstellungen in PostgreSQL und UI-Optionen im UIConfigStore."""
        assignments, params = self._build_module_update_clauses(update_data)
        db_trigger_fires = any(
            field is not None
            for field in (
                update_data.display_title,
                update_data.is_active,
                update_data.display_order,
            )
        )

        if assignments:
            assignments.append("updated_at = NOW()")
            params.append(module_name)
            query = f"""
                UPDATE modules
                SET {", ".join(assignments)}
                WHERE module_name = %s
                RETURNING module_name, display_title, is_active, display_order,
                          poll_interval_sec, current_slot, updated_at;
            """
            row = await self._execute_returning_one(query, tuple(params))
            if row is None:
                raise RecordNotFoundError(f"Modul '{module_name}' wurde nicht gefunden.")
        else:
            row = await self._fetch_single_module_row(module_name)

        ui_changed = self._ui_store.update_module_ui_settings(
            module_name,
            target_slot=update_data.target_slot,
            push_on_event=update_data.push_on_event,
            is_crisis=update_data.is_crisis,
        )

        if ui_changed and not db_trigger_fires:
            await self._notify_config_updated(
                module_name=module_name,
                is_active=bool(row["is_active"]),
            )

        return self._map_module_config_row(row)

    async def get_active_static_entries(self) -> list[StaticEntryRecord]:
        """Liest alle aktuell gültigen und aktiven Hinweise/Geburtstage aus static_entries."""
        query = """
            SELECT id, category, title, content, valid_from, valid_until, is_active, created_at
            FROM static_entries
            WHERE is_active = TRUE
              AND valid_from <= CURRENT_DATE
              AND (valid_until IS NULL OR valid_until >= CURRENT_DATE)
            ORDER BY created_at DESC, id DESC;
        """
        rows = await self._fetch_all(query, ())
        return [self._map_static_entry_row(row) for row in rows]

    async def get_all_static_entries(self) -> list[StaticEntryRecord]:
        """Liest alle Einträge aus static_entries (inkl. inaktiver) für /admin."""
        query = """
            SELECT id, category, title, content, valid_from, valid_until, is_active, created_at
            FROM static_entries
            ORDER BY created_at DESC, id DESC;
        """
        rows = await self._fetch_all(query, ())
        return [self._map_static_entry_row(row) for row in rows]

    async def create_static_entry(self, entry_data: StaticEntryCreate) -> StaticEntryRecord:
        """Legt einen neuen Eintrag in static_entries an."""
        effective_valid_from = entry_data.valid_from or date.today()
        if entry_data.valid_until is not None and entry_data.valid_until < effective_valid_from:
            raise ValueError("valid_until darf nicht vor valid_from liegen.")

        query = """
            INSERT INTO static_entries (category, title, content, valid_from, valid_until, is_active)
            VALUES (%s, %s, %s, %s, %s, %s)
            RETURNING id, category, title, content, valid_from, valid_until, is_active, created_at;
        """
        params = (
            entry_data.category,
            entry_data.title,
            entry_data.content,
            effective_valid_from,
            entry_data.valid_until,
            entry_data.is_active,
        )
        row = await self._execute_returning_one(query, params)
        assert row is not None
        return self._map_static_entry_row(row)

    async def update_static_entry(
        self,
        entry_id: int,
        update_data: StaticEntryUpdate,
    ) -> StaticEntryRecord:
        """Bearbeitet einen bestehenden Eintrag in static_entries und prüft den Datumsbereich."""
        if (
            not update_data.clear_valid_until
            and update_data.valid_from is not None
            and update_data.valid_until is not None
            and update_data.valid_until < update_data.valid_from
        ):
            raise ValueError("valid_until darf nicht vor valid_from liegen.")

        assignments, params = self._build_static_update_clauses(update_data)
        if not assignments:
            return await self._fetch_single_static_entry(entry_id)

        if update_data.valid_from is not None or (
            update_data.valid_until is not None and not update_data.clear_valid_until
        ):
            existing = await self._fetch_single_static_entry(entry_id)
            effective_valid_from = (
                update_data.valid_from
                if update_data.valid_from is not None
                else existing.valid_from
            )
            effective_valid_until = (
                None
                if update_data.clear_valid_until
                else (
                    update_data.valid_until
                    if update_data.valid_until is not None
                    else existing.valid_until
                )
            )
            if (
                effective_valid_until is not None
                and effective_valid_until < effective_valid_from
            ):
                raise ValueError("valid_until darf nicht vor valid_from liegen.")

        params.append(entry_id)
        query = f"""
            UPDATE static_entries
            SET {", ".join(assignments)}
            WHERE id = %s
            RETURNING id, category, title, content, valid_from, valid_until, is_active, created_at;
        """
        row = await self._execute_returning_one(query, tuple(params))
        if row is None:
            raise RecordNotFoundError(f"Statischer Eintrag mit ID {entry_id} nicht gefunden.")
        return self._map_static_entry_row(row)

    async def delete_static_entry(self, entry_id: int) -> None:
        """Löscht einen Eintrag dauerhaft aus static_entries."""
        query = "DELETE FROM static_entries WHERE id = %s RETURNING id;"
        row = await self._execute_returning_one(query, (entry_id,))
        if row is None:
            raise RecordNotFoundError(f"Statischer Eintrag mit ID {entry_id} nicht gefunden.")

    async def get_tile_configs(self) -> dict[str, str]:
        """Liest die Kachel-Überschriften aus dem UIConfigStore."""
        return self._ui_store.get_tile_configs()

    async def update_tile_configs(self, configs: dict[str, str]) -> dict[str, str]:
        """Speichert die neuen Kachel-Überschriften und benachrichtigt verbundene Monitore."""
        updated = self._ui_store.update_tile_configs(configs)
        await self._notify_config_updated(module_name="*", is_active=True)
        return updated

    async def get_crisis_config(self) -> CrisisConfigRecord:
        """Liest die globale Krisen- und Eilmeldungs-Konfiguration aus dem UIConfigStore."""
        return self._ui_store.get_crisis_config()

    async def update_crisis_config(self, update_data: CrisisConfigUpdate) -> CrisisConfigRecord:
        """Aktualisiert die globale Krisen- und Eilmeldungs-Konfiguration."""
        updated = self._ui_store.update_crisis_config(update_data)
        if updated.push_on_event or update_data.is_active is not None:
            await self._notify_config_updated(module_name="*", is_active=True)
        return updated

    async def _notify_config_updated(self, module_name: str, is_active: bool) -> None:
        """Sendet ein config_updated-Event über PostgreSQL NOTIFY oder den lokalen Push-Callback."""
        payload = {
            "event": "config_updated",
            "module": module_name,
            "is_active": is_active,
        }
        if self._pool is not None:
            try:
                async with self._pool.connection() as connection:
                    async with connection.transaction():
                        async with connection.cursor() as cursor:
                            await cursor.execute(
                                "SELECT pg_notify('terminal_updates', %s);",
                                (json.dumps(payload, ensure_ascii=False),),
                            )
                return
            except psycopg.Error as exc:
                logger.warning("Konnte pg_notify nicht senden, nutze lokalen Callback: %s", exc)

        if self._on_config_updated is not None:
            self._on_config_updated(payload)

    async def _fetch_single_module_row(self, module_name: str) -> DbRow:
        query = """
            SELECT module_name, display_title, is_active, display_order,
                   poll_interval_sec, current_slot, updated_at
            FROM modules
            WHERE module_name = %s;
        """
        rows = await self._fetch_all(query, (module_name,))
        if not rows:
            raise RecordNotFoundError(f"Modul '{module_name}' wurde nicht gefunden.")
        return rows[0]

    async def _fetch_single_module(self, module_name: str) -> ModuleConfigRecord:
        row = await self._fetch_single_module_row(module_name)
        return self._map_module_config_row(row)

    async def _fetch_single_static_entry(self, entry_id: int) -> StaticEntryRecord:
        query = """
            SELECT id, category, title, content, valid_from, valid_until, is_active, created_at
            FROM static_entries
            WHERE id = %s;
        """
        rows = await self._fetch_all(query, (entry_id,))
        if not rows:
            raise RecordNotFoundError(f"Statischer Eintrag mit ID {entry_id} nicht gefunden.")
        return self._map_static_entry_row(rows[0])

    async def _fetch_all(self, query: str, params: tuple[object, ...]) -> list[DbRow]:
        pool = await self._require_pool()
        try:
            async with pool.connection() as connection:
                async with connection.cursor() as cursor:
                    await cursor.execute(query, params)
                    return list(await cursor.fetchall())
        except psycopg.Error as exc:
            logger.error("PostgreSQL-Lesefehler: %s", exc)
            raise DatabaseConnectionError(f"Datenbank-Lesefehler: {exc}") from exc

    async def _execute_returning_one(
        self,
        query: str,
        params: tuple[object, ...],
    ) -> DbRow | None:
        pool = await self._require_pool()
        try:
            async with pool.connection() as connection:
                async with connection.transaction():
                    async with connection.cursor() as cursor:
                        await cursor.execute(query, params)
                        return await cursor.fetchone()
        except psycopg.Error as exc:
            logger.error("PostgreSQL-Schreibfehler: %s", exc)
            raise DatabaseConnectionError(f"Datenbank-Schreibfehler: {exc}") from exc

    @staticmethod
    def _build_module_update_clauses(
        update_data: ModuleConfigUpdate,
    ) -> tuple[list[str], list[object]]:
        assignments: list[str] = []
        params: list[object] = []

        if update_data.display_title is not None:
            assignments.append("display_title = %s")
            params.append(update_data.display_title)
        if update_data.is_active is not None:
            assignments.append("is_active = %s")
            params.append(update_data.is_active)
        if update_data.display_order is not None:
            assignments.append("display_order = %s")
            params.append(update_data.display_order)
        if update_data.poll_interval_sec is not None:
            assignments.append("poll_interval_sec = %s")
            params.append(update_data.poll_interval_sec)

        return assignments, params

    @staticmethod
    def _build_static_update_clauses(
        update_data: StaticEntryUpdate,
    ) -> tuple[list[str], list[object]]:
        assignments: list[str] = []
        params: list[object] = []

        if update_data.category is not None:
            assignments.append("category = %s")
            params.append(update_data.category)
        if update_data.title is not None:
            assignments.append("title = %s")
            params.append(update_data.title)
        if update_data.content is not None:
            assignments.append("content = %s")
            params.append(update_data.content)
        if update_data.valid_from is not None:
            assignments.append("valid_from = %s")
            params.append(update_data.valid_from)
        if update_data.clear_valid_until:
            assignments.append("valid_until = NULL")
        elif update_data.valid_until is not None:
            assignments.append("valid_until = %s")
            params.append(update_data.valid_until)
        if update_data.is_active is not None:
            assignments.append("is_active = %s")
            params.append(update_data.is_active)

        return assignments, params

    @staticmethod
    def _ensure_json_object(raw_payload: object, module_name: str) -> JsonObject:
        if not isinstance(raw_payload, dict):
            raise PayloadValidationError(
                f"Payload für Modul '{module_name}' ist kein JSON-Objekt."
            )
        checked: JsonObject = {}
        for key, value in raw_payload.items():
            checked[str(key)] = value  # type: ignore[assignment]
        return checked

    def _map_monitor_tile_row(self, row: DbRow) -> MonitorTileRecord:
        module_name = str(row["module_name"])
        display_title = str(row["display_title"])
        fetched_at = row["fetched_at"]
        if not isinstance(fetched_at, datetime):
            raise PayloadValidationError(f"Ungültiges fetched_at bei Modul '{module_name}'.")

        raw_payload = self._ensure_json_object(row["payload"], module_name)
        normalized_payload = normalize_module_payload(raw_payload, module_name, fetched_at)
        target_slot, push_on_event, is_crisis = self._ui_store.get_module_ui_settings(
            module_name,
            display_title,
        )

        return MonitorTileRecord(
            module_name=module_name,
            display_title=display_title,
            display_order=int(str(row["display_order"])),
            target_slot=target_slot,
            current_slot=int(str(row["current_slot"])),
            is_crisis=is_crisis,
            push_on_event=push_on_event,
            payload=normalized_payload,
            fetched_at=fetched_at,
        )

    def _map_historical_slot_row(self, row: DbRow) -> HistoricalSlotRecord:
        module_name = str(row["module_name"])
        fetched_at = row["fetched_at"]
        if not isinstance(fetched_at, datetime):
            raise PayloadValidationError(f"Ungültiges fetched_at bei Modul '{module_name}'.")

        raw_payload = self._ensure_json_object(row["payload"], module_name)
        normalized_payload = normalize_module_payload(raw_payload, module_name, fetched_at)

        return HistoricalSlotRecord(
            module_name=module_name,
            slot=int(str(row["slot"])),
            payload=normalized_payload,
            fetched_at=fetched_at,
        )

    def _map_module_config_row(self, row: DbRow) -> ModuleConfigRecord:
        updated_at = row["updated_at"]
        if not isinstance(updated_at, datetime):
            raise DatabaseConnectionError("Ungültiger Zeitstempel in modules.updated_at.")

        module_name = str(row["module_name"])
        display_title = str(row["display_title"])
        target_slot, push_on_event, is_crisis = self._ui_store.get_module_ui_settings(
            module_name,
            display_title,
        )

        return ModuleConfigRecord(
            module_name=module_name,
            display_title=display_title,
            is_active=bool(row["is_active"]),
            display_order=int(str(row["display_order"])),
            poll_interval_sec=int(str(row["poll_interval_sec"])),
            target_slot=target_slot,
            push_on_event=push_on_event,
            is_crisis=is_crisis,
            current_slot=int(str(row["current_slot"])),
            updated_at=updated_at,
        )

    @staticmethod
    def _map_static_entry_row(row: DbRow) -> StaticEntryRecord:
        valid_from = row["valid_from"]
        valid_until = row["valid_until"]
        created_at = row["created_at"]
        if not isinstance(valid_from, date) or not isinstance(created_at, datetime):
            raise DatabaseConnectionError("Ungültige Datumswerte in static_entries.")
        if valid_until is not None and not isinstance(valid_until, date):
            raise DatabaseConnectionError("Ungültiges valid_until in static_entries.")

        category_raw = str(row["category"])
        category: StaticEntryCategory
        if category_raw == "birthday":
            category = "birthday"
        elif category_raw == "announcement":
            category = "announcement"
        else:
            category = "info"

        return StaticEntryRecord(
            id=int(str(row["id"])),
            category=category,
            title=str(row["title"]),
            content=str(row["content"]),
            valid_from=valid_from,
            valid_until=valid_until,
            is_active=bool(row["is_active"]),
            created_at=created_at,
        )


# Rückwärtskompatibler Alias für bestehenden Code
FrontendDataExtractor = NexusDBManager
