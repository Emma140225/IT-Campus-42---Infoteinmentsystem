'''
listener.py
@EPaulus
'''

import asyncio
import json
import logging
import os
from collections.abc import AsyncGenerator

from typing import Any

import asyncpg

from core.ui_config_store import UIConfigStore
from push.event_contract import (ConfigUpdatedEvent, PG_NOTIFY_CHANNEL, SSE_HEARTBEAT_INTERVAL_SEC, TerminalEvent)

logger = logging.getLogger(__name__)

ALLOWED_EVENTS: frozenset[str] = frozenset({"data_updated", "config_updated", "static_updated"})

class PostgresPushHub:
    '''
    Verwaltet die asynchrone PostgreSQL LISTEN-Verbindung auf 'terminal_updates'
    und verteilt eingehende Echtzeitevents per SSE an alle Clients
    '''

    def __init__(
        self,
        dsn: str | None = None,
        ui_config_store: UIConfigStore | None = None,
    ) -> None:
        self.dsn = dsn or self._build_dsn_from_env()
        self._ui_store = ui_config_store
        self._subscribers: set[asyncio.Queue[str]] = set()
        self._listener_task: asyncio.Task[None] | None = None
        self._running = False

    @staticmethod
    def _build_dsn_from_env() -> str:
        host = os.getenv("POSTGRES_HOST", "db")
        port = os.getenv("POSTGRES_PORT", "5432")
        dbname = os.getenv("POSTGRES_DB", "infoterminal")
        user = os.getenv("DB_FRONTEND_USER") or os.getenv("POSTGRES_USER", "terminal_admin")
        password = os.getenv("DB_FRONTEND_PASSWORD") or os.getenv("POSTGRES_PASSWORD", "")
        return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"

    async def start(self) -> None:
        # Startet den Hintergrundtask für LISTEN inklusive Auto-Reconnect
        if self._running:
            return
        self._running = True
        self._listener_task = asyncio.create_task(self._listen_with_backoff())
        logger.info(f"PostgresPushHub gestartet (Kanal: {PG_NOTIFY_CHANNEL})")

    async def stop(self) -> None:
        # Beendet den Listener-Task beim Herunterfahren von Fast-API
        self._running = False
        if self._listener_task:
            self._listener_task.cancel()
            try:
                await self._listener_task
            except asyncio.CancelledError:
                pass
        logger.info("PostgresPushHub sauber gestoppt.")

    async def _listen_with_backoff(self) -> None:
        '''
        Verbindet sich mit PostgreSQL, registriert 'LISTEN terminal_updates'
        und baut die Verbindung bei Abbrüchen mit wachsendem Backoff neu auf
        '''
        backoff_sec = 1
        max_backoff_sec = 15
        had_disconnect = False

        while self._running:
            conn: asyncpg.Connection | None=None
            try:
                conn = await asyncpg.connect(self.dsn)
                await conn.add_listener(PG_NOTIFY_CHANNEL, self._handle_asyncpg_notify)
                logger.info(f"PostgresSQL LISTEN aktiv auf Kanal {PG_NOTIFY_CHANNEL}")

                # Nach einem DB-Neustart/Reconnect ein Sync-Signal an alle Browser senden
                if had_disconnect:
                    sync_event: ConfigUpdatedEvent = {
                        "event": "config_updated",
                        "module": "*",
                        "is_active": True
                    }
                    self._on_pg_notify(json.dumps(sync_event))
                    had_disconnect = False
                backoff_sec = 1

                # Verbindung offen halten, solange FastAPI und die DB läuft
                while self._running and not conn.is_closed():
                    await asyncio.sleep(1)
            
            except asyncio.CancelledError:
                break
            except Exception as exc:
                had_disconnect = True
                logger.error(f"LISTEN-Verbindung unterbrochen ({exc}). Reconnect in {backoff_sec}...")
                await asyncio.sleep(backoff_sec)
                backoff_sec = min(backoff_sec*2, max_backoff_sec)
            finally:
                if conn is not None and not conn.is_closed():
                    await conn.close()

    def _handle_asyncpg_notify(self, connection: asyncpg.Connection, pid: int, channel: str, payload: str,) -> None:
        '''Adapter für die 4 Callback-Parameter von asyncpg auf _on_pg_notify(payload_raw)'''
        self._on_pg_notify(payload)


    def publish_event(self, event: dict[str, Any]) -> None:
        '''Verteilt ein Event-Dictionary direkt an alle verbundenen SSE-Clients.'''
        self._on_pg_notify(json.dumps(event, ensure_ascii=False))

    def _on_pg_notify(self, payload_raw: str) -> None:
        '''
        Validiert den JSON-Payload aus PostgreSQL und legt sie in alle Client-Queues
        '''
        try:
            event: TerminalEvent = json.loads(payload_raw)
            if not isinstance(event, dict) or event.get("event") not in ALLOWED_EVENTS:
                logger.warning(f"Unbekanntes Event auf {PG_NOTIFY_CHANNEL} ignoriert: {payload_raw}")
                return
            if event["event"] == "data_updated" and self._ui_store is not None:
                module_name = str(event.get("module") or "")
                if module_name and not self._ui_store.is_push_enabled(module_name):
                    logger.debug(
                        "SSE-Push für Modul '%s' unterdrückt (push_on_event=False).",
                        module_name,
                    )
                    return
            serialized = json.dumps(event, ensure_ascii=False)
            event_name = event["event"]
            sse_frame = f"event: {event_name}\ndata: {serialized}\n\n"
            for queue in list(self._subscribers):
                try:
                    queue.put_nowait(sse_frame)
                except asyncio.QueueFull:
                    logger.warning("Subscriber-Queue voll – Event für langsamen Client übersprungen.")
        except json.JSONDecodeError:
            logger.warning(f"Ungültige JSON Payload auf {PG_NOTIFY_CHANNEL} empfangen: {payload_raw}")

    async def subscribe(self) -> AsyncGenerator[str, None]:
        '''
        Async-Generator für den FastAPI SSE-Endpunkt ('/events').
        Liefert SSE-formatierte Events ('data: {...}\n\n') sowie periodische
        Heartbeat-Kommentare (': keep-alive\n\n') gegen Proxy-Timeouts
        '''
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self._subscribers.add(queue)
        logger.info(f"Neuer SSE-Client verbunden (aktiv: {len(self._subscribers)})")
        try:
            while self._running:
                try:
                    sse_frame = await asyncio.wait_for(queue.get(), timeout=SSE_HEARTBEAT_INTERVAL_SEC)
                    yield sse_frame
                except asyncio.TimeoutError:
                    yield ": keep_alive\n\n"
        finally:
            self._subscribers.discard(queue)
            logger.info(f"SSE-Client getrennt (aktiv: {len(self._subscribers)})")