# test_frontend_api.py
# @SvSe

# Standard-Module, pytest und FastAPI TestClient laden
from __future__ import annotations

import asyncio
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Frontend-Verzeichnis in sys.path aufnehmen, damit lokale Imports beim Testlauf funktionieren
FRONTEND_DIR = Path(__file__).resolve().parent.parent
if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

# Zu testende Anwendung, Konfiguration, Modelle und Abhängigkeiten importieren
from core.config import DatabaseConfig  # noqa: E402
from core.models import (  # noqa: E402
    CrisisConfigRecord,
    CrisisConfigUpdate,
    DatabaseConnectionError,
    HistoricalSlotRecord,
    ListItem,
    ListPayload,
    ModuleConfigRecord,
    ModuleConfigUpdate,
    MonitorTileRecord,
    RecordNotFoundError,
    StaticEntryCreate,
    StaticEntryRecord,
    StaticEntryUpdate,
)
from core.ui_config_store import UIConfigStore  # noqa: E402
from data_extractor import FrontendDataExtractor  # noqa: E402
from main import app  # noqa: E402
from nexus_db_manager import NexusDBManager  # noqa: E402
from push.listener import PostgresPushHub  # noqa: E402
from routers.dependencies import get_db_manager, get_extractor  # noqa: E402


# In-Memory-Attrappe für den DB-Manager, um API-Tests ohne echte Datenbank auszuführen
class FakeDataExtractor:
    """In-Memory-Implementierung von DataExtractorProtocol für schnelle API-Tests ohne PostgreSQL."""

    # Legt Testdaten für Module, Kacheln, statische Einträge, Tile- und Krisen-Configs an
    def __init__(self, fail_with_db_error: bool = False) -> None:
        self.fail_with_db_error = fail_with_db_error
        now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)
        # Beispiel-Modul für die Admin- und Monitor-Endpunkte
        self.modules: dict[str, ModuleConfigRecord] = {
            "BSI": ModuleConfigRecord(
                module_name="BSI",
                display_title="BSI Sicherheitshinweise",
                is_active=True,
                display_order=10,
                poll_interval_sec=3600,
                current_slot=0,
                updated_at=now,
            )
        }
        # Beispiel-Kachel für /api/tiles und /api/monitor-data
        self.tiles: list[MonitorTileRecord] = [
            MonitorTileRecord(
                module_name="BSI",
                display_title="BSI Sicherheitshinweise",
                display_order=10,
                current_slot=0,
                payload=ListPayload(
                    items=[ListItem(primary="Hinweis 1", secondary="Details", badge="Hoch")],
                    updated_at=now.isoformat(),
                ),
                fetched_at=now,
            )
        ]
        # Beispiel-Eintrag für statische Meldungen
        self.static_entries: dict[int, StaticEntryRecord] = {
            1: StaticEntryRecord(
                id=1,
                category="birthday",
                title="Alles Gute!",
                content="Herzlichen Glückwunsch",
                valid_from=date(2026, 11, 29),
                valid_until=date(2026, 12, 1),
                is_active=True,
                created_at=now,
            )
        }
        self._next_id = 2
        # Standard-Überschriften der vier Dashboard-Kacheln
        self.tile_configs: dict[str, str] = {
            "it-security-news": "IT-Sicherheit & News",
            "canteen-events": "Essensplan & Haustermine",
            "local-messages": "Lokale Meldungen",
            "fake-news": "Fake News",
        }
        # Standard-Krisen-Konfiguration im Testspeicher
        self.crisis_config = CrisisConfigRecord(
            is_active=False,
            custom_message="",
            push_on_event=True,
            updated_at=now,
        )

    # Simuliert bei Bedarf einen Datenbankausfall für 503-Fehler-Tests
    def _guard_db(self) -> None:
        if self.fail_with_db_error:
            raise DatabaseConnectionError("Simulierter PostgreSQL-Ausfall")

    # Dummy-Connect ohne echte Netzwerkverbindung
    async def connect(self) -> None:
        return None

    # Dummy-Close ohne echte Netzwerkverbindung
    async def close(self) -> None:
        return None

    # Gibt die im Speicher hinterlegten aktiven Kacheln zurück
    async def get_active_tiles(self) -> list[MonitorTileRecord]:
        self._guard_db()
        return list(self.tiles)

    # Gibt eine leere Historie zurück (für API-Tests ausreichend)
    async def get_module_history(self, module_name: str) -> list[HistoricalSlotRecord]:
        self._guard_db()
        return []

    # Gibt alle registrierten Test-Module zurück
    async def get_all_modules(self) -> list[ModuleConfigRecord]:
        self._guard_db()
        return list(self.modules.values())

    # Aktualisiert ein Test-Modul im Speicher oder wirft RecordNotFoundError
    async def update_module_config(
        self,
        module_name: str,
        update_data: ModuleConfigUpdate,
    ) -> ModuleConfigRecord:
        self._guard_db()
        existing = self.modules.get(module_name)
        if existing is None:
            raise RecordNotFoundError(f"Modul '{module_name}' wurde nicht gefunden.")
        updated = existing.model_copy(
            update={
                "display_title": update_data.display_title or existing.display_title,
                "is_active": existing.is_active if update_data.is_active is None else update_data.is_active,
                "display_order": (
                    existing.display_order if update_data.display_order is None else update_data.display_order
                ),
                "poll_interval_sec": (
                    existing.poll_interval_sec
                    if update_data.poll_interval_sec is None
                    else update_data.poll_interval_sec
                ),
                "push_on_event": (
                    existing.push_on_event
                    if update_data.push_on_event is None
                    else update_data.push_on_event
                ),
                "is_crisis": (
                    existing.is_crisis
                    if update_data.is_crisis is None
                    else update_data.is_crisis
                ),
                "target_slot": (
                    existing.target_slot
                    if update_data.target_slot is None
                    else update_data.target_slot
                ),
            }
        )
        self.modules[module_name] = updated
        return updated

    # Gibt die aktuelle Test-Krisen-Konfiguration zurück
    async def get_crisis_config(self) -> CrisisConfigRecord:
        self._guard_db()
        return self.crisis_config

    # Aktualisiert die Test-Krisen-Konfiguration im Speicher
    async def update_crisis_config(self, update_data: CrisisConfigUpdate) -> CrisisConfigRecord:
        self._guard_db()
        self.crisis_config = self.crisis_config.model_copy(
            update={
                "is_active": self.crisis_config.is_active if update_data.is_active is None else update_data.is_active,
                "custom_message": self.crisis_config.custom_message if update_data.custom_message is None else update_data.custom_message,
                "push_on_event": self.crisis_config.push_on_event if update_data.push_on_event is None else update_data.push_on_event,
            }
        )
        return self.crisis_config

    # Gibt nur aktive statische Einträge zurück
    async def get_active_static_entries(self) -> list[StaticEntryRecord]:
        self._guard_db()
        return [entry for entry in self.static_entries.values() if entry.is_active]

    # Gibt alle statischen Einträge (aktiv und inaktiv) zurück
    async def get_all_static_entries(self) -> list[StaticEntryRecord]:
        self._guard_db()
        return list(self.static_entries.values())

    # Legt einen neuen statischen Eintrag im Speicher an und prüft das Datum
    async def create_static_entry(self, entry_data: StaticEntryCreate) -> StaticEntryRecord:
        self._guard_db()
        effective_from = entry_data.valid_from or date.today()
        if entry_data.valid_until is not None and entry_data.valid_until < effective_from:
            raise ValueError("valid_until darf nicht vor valid_from liegen.")
        entry = StaticEntryRecord(
            id=self._next_id,
            category=entry_data.category,
            title=entry_data.title,
            content=entry_data.content,
            valid_from=effective_from,
            valid_until=entry_data.valid_until,
            is_active=entry_data.is_active,
            created_at=datetime.now(timezone.utc),
        )
        self.static_entries[self._next_id] = entry
        self._next_id += 1
        return entry

    # Bearbeitet einen vorhandenen statischen Eintrag im Speicher
    async def update_static_entry(
        self,
        entry_id: int,
        update_data: StaticEntryUpdate,
    ) -> StaticEntryRecord:
        self._guard_db()
        existing = self.static_entries.get(entry_id)
        if existing is None:
            raise RecordNotFoundError(f"Statischer Eintrag mit ID {entry_id} nicht gefunden.")
        effective_from = update_data.valid_from or existing.valid_from
        effective_until = (
            None
            if update_data.clear_valid_until
            else (update_data.valid_until if update_data.valid_until is not None else existing.valid_until)
        )
        if effective_until is not None and effective_until < effective_from:
            raise ValueError("valid_until darf nicht vor valid_from liegen.")
        updated = existing.model_copy(
            update={
                "category": update_data.category or existing.category,
                "title": update_data.title or existing.title,
                "content": update_data.content or existing.content,
                "valid_from": effective_from,
                "valid_until": effective_until,
                "is_active": existing.is_active if update_data.is_active is None else update_data.is_active,
            }
        )
        self.static_entries[entry_id] = updated
        return updated

    # Löscht einen statischen Eintrag anhand seiner ID aus dem Speicher
    async def delete_static_entry(self, entry_id: int) -> None:
        self._guard_db()
        if entry_id not in self.static_entries:
            raise RecordNotFoundError(f"Statischer Eintrag mit ID {entry_id} nicht gefunden.")
        del self.static_entries[entry_id]

    # Gibt eine Kopie der Kachel-Überschriften zurück
    async def get_tile_configs(self) -> dict[str, str]:
        self._guard_db()
        return dict(self.tile_configs)

    # Aktualisiert die Kachel-Überschriften im Speicher
    async def update_tile_configs(self, configs: dict[str, str]) -> dict[str, str]:
        self._guard_db()
        self.tile_configs.update(configs)
        return dict(self.tile_configs)

    # Gibt das konfigurierte Wechsel-Intervall zurück
    async def get_rotation_interval_sec(self) -> int:
        self._guard_db()
        return getattr(self, "rotation_interval_sec", 60)

    # Aktualisiert das Wechsel-Intervall im Speicher
    async def update_rotation_interval_sec(self, interval_sec: int) -> int:
        self._guard_db()
        self.rotation_interval_sec = max(8, min(3600, int(interval_sec)))
        return self.rotation_interval_sec


# Pytest-Fixture: Stellt eine frische FakeDataExtractor-Instanz pro Test bereit
@pytest.fixture
def fake_extractor() -> FakeDataExtractor:
    return FakeDataExtractor()


# Pytest-Fixture: Erstellt einen FastAPI-TestClient mit überschriebener DB-Abhängigkeit
@pytest.fixture
def client(fake_extractor: FakeDataExtractor) -> TestClient:
    app.dependency_overrides[get_extractor] = lambda: fake_extractor
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


# Test: Prüft Fallback-Werte und Passwort-Encoding bei DatabaseConfig.from_environment()
def test_database_config_handles_empty_port(monkeypatch: pytest.MonkeyPatch) -> None:
    """Leerer POSTGRES_PORT in der Umgebung fällt sicher auf Port 5432 zurück."""
    # Leere Host-/Port-Werte und Sonderzeichen-Passwort simulieren
    monkeypatch.setenv("POSTGRES_HOST", " ")
    monkeypatch.setenv("POSTGRES_PORT", "   ")
    monkeypatch.setenv("POSTGRES_DB", "infoterminal")
    monkeypatch.setenv("DB_FRONTEND_USER", "frontend_app")
    monkeypatch.setenv("DB_FRONTEND_PASSWORD", "p@ss:word!")

    # Fallbacks und URL-Kodierung im DSN prüfen
    config = DatabaseConfig.from_environment()
    assert config.host == "db"
    assert config.port == 5432
    assert "p%40ss%3Aword%21" in config.build_dsn()


# Test: Prüft, dass fehlerhafte Ringpuffer-Slots beim Historien-Abruf übersprungen werden
def test_get_module_history_skips_invalid_slot(monkeypatch: pytest.MonkeyPatch) -> None:
    """Defekte Ringpuffer-Slots werden geloggt und übersprungen statt den Abruf abzubrechen."""
    extractor = FrontendDataExtractor(
        DatabaseConfig(host="db", port=5432, database_name="infoterminal", username="u", password="p")
    )
    now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)

    # Mock-Abfrage liefert einen ungültigen und einen gültigen Slot
    async def fake_fetch_all(query: str, params: tuple[object, ...]) -> list[dict[str, object]]:
        return [
            {"module_name": "BSI", "slot": 0, "payload": {"layout": "unbekannt"}, "fetched_at": now},
            {"module_name": "BSI", "slot": 1, "payload": {"layout": "list", "items": []}, "fetched_at": now},
        ]

    # Nur der gültige Slot 1 darf im Ergebnis landen
    monkeypatch.setattr(extractor, "_fetch_all", fake_fetch_all)
    history = asyncio.run(extractor.get_module_history("BSI"))
    assert len(history) == 1
    assert history[0].slot == 1


# Test: Prüft, dass die HTML-Seiten / und /admin erfolgreich gerendert werden
def test_html_views_render_successfully(client: TestClient) -> None:
    """Monitor-Seite (/) und Admin-Dashboard (/admin) liefern HTTP 200 HTML."""
    monitor_resp = client.get("/")
    assert monitor_resp.status_code == 200
    assert "NEXUSLIVE" in monitor_resp.text

    admin_resp = client.get("/admin")
    assert admin_resp.status_code == 200
    assert "Verwaltung" in admin_resp.text


# Test: Prüft die öffentlichen REST-Endpunkte für den Monitor
def test_monitor_api_endpoints(client: TestClient) -> None:
    """Monitor-REST-Endpunkte liefern aktive Kacheln und statische Einträge."""
    assert client.get("/api/tiles").status_code == 200
    assert client.get("/api/static-entries").status_code == 200
    combined = client.get("/api/monitor-data")
    assert combined.status_code == 200
    body = combined.json()
    assert len(body["tiles"]) == 1
    assert len(body["static_entries"]) == 1


# Test: Prüft Modul-Abfrage, PATCH-Updates und Validierungs-/404-Fehler im Admin-Bereich
def test_admin_modules_endpoints_and_errors(client: TestClient) -> None:
    """Modul-Abfrage, Update, 404 bei unbekanntem Modul und 422 bei zu kleinem Intervall."""
    assert len(client.get("/api/admin/modules").json()) == 1

    # Gültiges Teil-Update durchführen
    patched = client.patch(
        "/api/admin/modules/BSI",
        json={"display_title": "BSI Warnungen", "is_active": False, "poll_interval_sec": 120},
    )
    assert patched.status_code == 200
    assert patched.json()["display_title"] == "BSI Warnungen"
    assert patched.json()["is_active"] is False

    # Fehlerfälle (unbekanntes Modul -> 404, ungültige Grenzen/Slots -> 422) testen
    assert client.patch("/api/admin/modules/UNKNOWN", json={"is_active": True}).status_code == 404
    assert client.patch("/api/admin/modules/BSI", json={"poll_interval_sec": 5}).status_code == 422
    assert client.patch("/api/admin/modules/BSI", json={"display_order": -1}).status_code == 422
    assert client.patch("/api/admin/modules/BSI", json={"display_order": 40000}).status_code == 422
    assert client.patch("/api/admin/modules/BSI", json={"target_slot": "ungueltig"}).status_code == 422
    # UI-Felder (target_slot, push_on_event, is_crisis) gemeinsam aktualisieren
    valid_order = client.patch(
        "/api/admin/modules/BSI",
        json={"display_order": 100, "target_slot": "canteen-events", "push_on_event": False, "is_crisis": True},
    )
    assert valid_order.status_code == 200
    assert valid_order.json()["display_order"] == 100
    assert valid_order.json()["target_slot"] == "canteen-events"
    assert valid_order.json()["push_on_event"] is False
    assert valid_order.json()["is_crisis"] is True


# Test: Prüft GET und PATCH auf /api/admin/crisis-config
def test_crisis_config_endpoints(client: TestClient) -> None:
    """Krisen-Konfiguration abfragen und aktualisieren."""
    get_resp = client.get("/api/admin/crisis-config")
    assert get_resp.status_code == 200
    assert get_resp.json()["is_active"] is False

    patch_resp = client.patch(
        "/api/admin/crisis-config",
        json={"is_active": True, "custom_message": "Wichtige Eilmeldung Test", "push_on_event": True},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["is_active"] is True
    assert patch_resp.json()["custom_message"] == "Wichtige Eilmeldung Test"


# Test: Prüft Anlegen, Aktualisieren, Datumsvalidierung und Löschen statischer Einträge
def test_admin_static_entries_crud_and_validation(client: TestClient) -> None:
    """CRUD-Lebenszyklus inklusive Datumsprüfung (400), clear_valid_until und 404."""
    # Ungültiger Datumsbereich beim Anlegen muss 400 liefern
    invalid_post = client.post(
        "/api/admin/static-entries",
        json={
            "category": "info",
            "title": "Ungültig",
            "content": "Datum falsch",
            "valid_from": "2026-12-10",
            "valid_until": "2026-12-01",
        },
    )
    assert invalid_post.status_code == 400

    # Gültigen Eintrag anlegen
    created = client.post(
        "/api/admin/static-entries",
        json={
            "category": "announcement",
            "title": "Haustermin",
            "content": "Treffpunkt 14 Uhr",
            "valid_from": "2026-11-29",
            "valid_until": "2026-12-05",
            "is_active": True,
        },
    )
    assert created.status_code == 201
    entry_id = created.json()["id"]

    # Ungültiges Enddatum beim Update muss 400 liefern
    invalid_patch = client.patch(
        f"/api/admin/static-entries/{entry_id}",
        json={"valid_until": "2026-11-01"},
    )
    assert invalid_patch.status_code == 400

    # Enddatum per clear_valid_until entfernen
    cleared_patch = client.patch(
        f"/api/admin/static-entries/{entry_id}",
        json={"title": "Haustermin Neu", "clear_valid_until": True},
    )
    assert cleared_patch.status_code == 200
    assert cleared_patch.json()["valid_until"] is None

    # Löschen und erneutes Löschen (404) prüfen
    assert client.delete(f"/api/admin/static-entries/{entry_id}").status_code == 204
    assert client.delete(f"/api/admin/static-entries/{entry_id}").status_code == 404


# Test: Prüft, dass ein Datenbankfehler sauber als HTTP 503 gemeldet wird
def test_database_connection_error_returns_503() -> None:
    """Bei einem DatabaseConnectionError liefern die API-Endpunkte HTTP 503."""
    broken_extractor = FakeDataExtractor(fail_with_db_error=True)
    app.dependency_overrides[get_extractor] = lambda: broken_extractor
    try:
        test_client = TestClient(app)
        resp = test_client.get("/api/monitor-data")
        assert resp.status_code == 503
    finally:
        app.dependency_overrides.clear()


# Test: Prüft Lesen und Schreiben von Kachel-Überschriften in Admin- und Monitor-API
def test_tile_configs_crud_and_monitor_response() -> None:
    """Prüft Abruf und Aktualisierung der Kachel-Überschriften über die Admin- und Monitor-API."""
    extractor = FakeDataExtractor()
    app.dependency_overrides[get_extractor] = lambda: extractor
    try:
        test_client = TestClient(app)
        get_res = test_client.get("/api/admin/tile-configs")
        assert get_res.status_code == 200
        assert get_res.json()["it-security-news"] == "IT-Sicherheit & News"

        put_res = test_client.put(
            "/api/admin/tile-configs",
            json={"it-security-news": "Cyber Security & News"},
        )
        assert put_res.status_code == 200
        assert put_res.json()["it-security-news"] == "Cyber Security & News"

        mon_res = test_client.get("/api/monitor-data")
        assert mon_res.status_code == 200
        assert mon_res.json()["tile_configs"]["it-security-news"] == "Cyber Security & News"
    finally:
        app.dependency_overrides.clear()


# Test: Stellt sicher, dass die alten Aliase weiterhin auf die neuen Klassen/Funktionen zeigen
def test_nexus_db_manager_alias_and_dependency() -> None:
    """Verifiziert die Umbenennung in NexusDBManager und die Kompatibilität zu FrontendDataExtractor."""
    assert NexusDBManager is FrontendDataExtractor
    assert get_db_manager is get_extractor


# Test: Prüft, dass NexusDBManager ohne Schema-Änderungen an db/01-init.sql funktioniert
def test_nexus_db_manager_works_with_original_init_sql_schema(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Stellt sicher, dass NexusDBManager nur Original-Spalten aus db/01-init.sql abfragt und UI-Daten im Store hält."""
    store = UIConfigStore(tmp_path / "ui_config.json")
    events_emitted: list[dict[str, object]] = []
    manager = NexusDBManager(
        DatabaseConfig(host="db", port=5432, database_name="infoterminal", username="u", password="p"),
        ui_config_store=store,
        on_config_updated=lambda payload: events_emitted.append(payload),
    )
    now = datetime(2026, 11, 29, 12, 0, tzinfo=timezone.utc)

    # Fake-SQL-Abfrage prüft, dass keine nicht existierenden UI-Spalten abgefragt werden
    async def fake_fetch_all(query: str, params: tuple[object, ...]) -> list[dict[str, object]]:
        assert "target_slot" not in query
        assert "is_crisis" not in query
        assert "push_on_event" not in query
        if "FROM v_active_monitor_tiles" in query:
            return [
                {
                    "module_name": "VGN",
                    "display_title": "Abfahrten",
                    "display_order": 100,
                    "current_slot": 0,
                    "payload": {"layout": "list", "items": []},
                    "fetched_at": now,
                }
            ]
        return [
            {
                "module_name": "VGN",
                "display_title": "Abfahrten",
                "is_active": True,
                "display_order": 100,
                "poll_interval_sec": 3600,
                "current_slot": 0,
                "updated_at": now,
            }
        ]

    monkeypatch.setattr(manager, "_fetch_all", fake_fetch_all)

    # Kacheln laden und automatisch abgeleitete UI-Defaults prüfen
    tiles = asyncio.run(manager.get_active_tiles())
    assert len(tiles) == 1
    assert tiles[0].display_order == 100
    assert tiles[0].target_slot == "canteen-events"
    assert tiles[0].push_on_event is True
    assert tiles[0].is_crisis is False

    # UI-only Update darf keine SQL-Spalten target_slot/push_on_event/is_crisis anfassen
    updated = asyncio.run(
        manager.update_module_config(
            "VGN",
            ModuleConfigUpdate(target_slot="local-messages", push_on_event=False, is_crisis=True),
        )
    )
    assert updated.target_slot == "local-messages"
    assert updated.push_on_event is False
    assert updated.is_crisis is True
    assert len(events_emitted) == 1
    assert events_emitted[0]["event"] == "config_updated"

    # Persistenz in tile_configs und crisis_config ohne DB-Tabellen
    tile_cfgs = asyncio.run(manager.update_tile_configs({"fake-news": "Satire & Spaß"}))
    assert tile_cfgs["fake-news"] == "Satire & Spaß"

    crisis_cfg = asyncio.run(
        manager.update_crisis_config(
            CrisisConfigUpdate(is_active=True, custom_message="Test-Alarm", push_on_event=True)
        )
    )
    assert crisis_cfg.is_active is True
    assert crisis_cfg.custom_message == "Test-Alarm"

    # Reload aus Datei verifizieren
    reloaded_store = UIConfigStore(tmp_path / "ui_config.json")
    assert reloaded_store.get_tile_configs()["fake-news"] == "Satire & Spaß"
    assert reloaded_store.get_crisis_config().custom_message == "Test-Alarm"
    assert reloaded_store.get_module_ui_settings("VGN") == ("local-messages", False, True)


# Test: Prüft, dass PostgresPushHub SSE-Pushes anhand von push_on_event im UIConfigStore filtert
def test_push_hub_respects_push_on_event_from_ui_store(tmp_path: Path) -> None:
    """Unterdrückt data_updated SSE-Events für Module mit push_on_event=False ohne DB-Trigger-Änderung."""
    # Store und Push-Hub mit Test-Subscriber-Queue einrichten
    store = UIConfigStore(tmp_path / "ui_config.json")
    store.update_module_ui_settings("VGN", push_on_event=False)
    hub = PostgresPushHub(dsn="postgresql://u:p@db:5432/infoterminal", ui_config_store=store)
    queue: asyncio.Queue[str] = asyncio.Queue(maxsize=10)
    hub._subscribers.add(queue)

    # Event für VGN muss unterdrückt werden, Event für BSI muss durchkommen
    hub._on_pg_notify('{"event":"data_updated","module":"VGN","slot":0,"timestamp":"2026-11-30T12:00:00Z"}')
    assert queue.empty()

    hub._on_pg_notify('{"event":"data_updated","module":"BSI","slot":1,"timestamp":"2026-11-30T12:00:00Z"}')
    assert not queue.empty()
    assert "BSI" in queue.get_nowait()


# Test: Prüft GET/PUT /api/admin/rotation-config, Monitor-Ausgabe und Persistenz im UIConfigStore
def test_rotation_config_endpoints_and_persistence(client: TestClient, tmp_path: Path) -> None:
    """Prüft das Wechsel-Intervall über Admin-API, Monitor-API und UIConfigStore."""
    initial = client.get("/api/admin/rotation-config")
    assert initial.status_code == 200
    assert initial.json() == {"rotation_interval_sec": 60}

    invalid = client.put("/api/admin/rotation-config", json={"rotation_interval_sec": 3})
    assert invalid.status_code == 422

    updated = client.put("/api/admin/rotation-config", json={"rotation_interval_sec": 40})
    assert updated.status_code == 200
    assert updated.json() == {"rotation_interval_sec": 40}

    monitor = client.get("/api/monitor-data")
    assert monitor.status_code == 200
    assert monitor.json()["rotation_interval_sec"] == 40

    # Persistenz im UIConfigStore nach Neuladen verifizieren
    store = UIConfigStore(tmp_path / "ui_config.json")
    assert store.update_rotation_interval_sec(32) == 32
    reloaded = UIConfigStore(tmp_path / "ui_config.json")
    assert reloaded.get_rotation_interval_sec() == 32

    # Banner-Auswahl als target_slot muss über Admin-API akzeptiert werden
    banner_res = client.patch("/api/admin/modules/BSI", json={"target_slot": "banner"})
    assert banner_res.status_code == 200
    assert banner_res.json()["target_slot"] == "banner"
