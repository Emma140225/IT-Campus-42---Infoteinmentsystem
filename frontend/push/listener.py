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

from .event_contract import (PG_NOTIFY_CHANNEL, SSE_HEARTBEAT_INTERVAL_SEC, TerminalEvent)

logger = logging.getLogger(__name__)

class PostgresPushHub:
    '''
    Verwaltet die asynchrone PostgreSQL LISTEN-Verbindung auf 'terminal_updates'
    und verteilt eingehende Echtzeitevents per SSE an alle Clients
    '''

    def __init__(self, dsn: str | None=None) -> None:
        self.dsn = dsn or self._build_dsn_from_env()
        self._subscribers: set[asyncio.Queue[str]] = set()
        self._listener_task: asyncio.Task[None] | None=None
        self._running = False

    @staticmethod
    def _build_dsn_from_env() -> str:
        host = os.getenv("POSTGRES_HOST", "db")
        port = os.getenv("POSTGRES_PORT", "5432")
        dbname = os.getenv("POSTGRES_DB", "infoterminal")
        user = os.getenv("POSTGRES_USER", "terminal_admin")
        password = os.getenv("POSTGRES_PASSWORD", "")
        return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"

    async def start(self) -> None:
        # Startet den Hintergrundtask für LISTEN inklusive Auto-Reconnect
        self._running = True
        self._listener_task = asyncio.create_task(self._listen_with_backoff())

    async def stop(self) -> None:
        # Beendet den Listener-Task beim Herunterfahren von Fast-API
        self._running = False
        if self._listener_task:
            self._listener_task.cancel()

    async def _listen_with_backoff(self) -> None:
        '''
        Verbindet sich mit PostgreSQL, registriert 'LISTEN terminal_updates'
        und baut die Verbindung bei Abbrüchen mit wachsendem Backoff neu auf
        '''
        raise NotImplementedError("Wird in der nächsten Phase implementiert")

    def _on_pg_notify(self, payload_raw: str) -> None:
        '''
        Validiert den JSON-Payload aus PostgreSQL und legt sie in alle Client-Queues
        '''
        try:
            event: TerminalEvent = json.loads(payload_raw)
            serialized = json.dump(event)
            for queue in list(self._subscribers):
                queue.put_nowait(serialized)
        except json.JSONDecodeError:
            logger.warning(f"Ungültige JSON Payload auf {PG_NOTIFY_CHANNEL} empfangen: {payload_raw}")

    async def subscribe(self) -> AsyncGenerator[str, None]:
        '''
        Async-Generator für den FastAPI SSE-Endpunkt ('/events').
        Liefert SSE-formatierte Events ('data: {...}\n\n') sowie periodische
        Heartbeat-Kommentare (': keep-alive\n\n') gegen Proxy-Timeouts
        '''
        queue: asyncio.Queue[str] = asyncio.Queue()
        self._subscribers.add(queue)
        try:
            while True:
                try:
                    data = await asyncio.wait_for(queue.get(), timeout = SSE_HEARTBEAT_INTERVAL_SEC)
                    yield f"data: {data}\n\n"
                except TimeoutError:
                    yield ": keep_alive\n\n"
        finally:
            self._subscribers.discard(queue)