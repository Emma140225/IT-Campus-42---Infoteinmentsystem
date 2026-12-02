# ui_config_store.py
# @SvSe
# Dateibasierter Speicher für Frontend-UI-Konfigurationen (Kachel-Titel, Krisen-Ticker,
# Modul-Slot-Zuordnung, Push- und Krisen-Flags), ohne dass db/01-init.sql geändert werden muss.

# Standard-Module für JSON, Logging, Dateisystem-Zugriff, Thread-Sicherheit und Zeitstempel laden
from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .models import CrisisConfigRecord, CrisisConfigUpdate

# Logger für Warnungen beim Lesen/Schreiben der Konfigurationsdatei
logger = logging.getLogger(__name__)

# Erlaubte Ziel-Bereiche (4 Kacheln + unterer Banner) auf dem Monitor-Dashboard
VALID_TARGET_SLOTS: tuple[str, ...] = (
    "it-security-news",
    "canteen-events",
    "local-messages",
    "fake-news",
    "banner",
)

# Standard-Überschriften für die vier Kachel-Slots
DEFAULT_TILE_CONFIGS: dict[str, str] = {
    "it-security-news": "IT-Sicherheit & News",
    "canteen-events": "Essensplan & Haustermine",
    "local-messages": "Lokale Meldungen",
    "fake-news": "Fake News",
}

# Standard-Wechselintervall je Kachel in Sekunden (Versatz = Intervall / 4 Kacheln)
DEFAULT_ROTATION_INTERVAL_SEC = 60
MIN_ROTATION_INTERVAL_SEC = 8
MAX_ROTATION_INTERVAL_SEC = 3600


# Ermittelt anhand von Modulname oder Anzeigetitel die passende Standard-Kachel
def infer_default_target_slot(module_name: str, display_title: str = "") -> str:
    """Leitet die Standard-Kachel eines Moduls anhand seines Namens oder Titels ab."""
    name = module_name.lower()
    title = display_title.lower()

    # Warn-Module (NINA / Bundeswarndienst) standardmäßig dem Banner zuordnen
    if "nina" in name or "bundeswarndienst" in name:
        return "banner"

    # Sicherheits-Module in die erste Kachel einordnen
    if (
        "bsi" in name
        or "cert" in name
        or "sicherheit" in title
        or "heise" in name
        or "it-news" in name
    ):
        return "it-security-news"

    # Mensa-, Termin-, Campus- und Nahverkehrsmodule in die zweite Kachel einordnen
    if (
        "mensa" in name
        or "essen" in name
        or "speiseplan" in name
        or "canteen" in name
        or "termin" in name
        or "campusinfo" in name
        or "vgn" in name
    ):
        return "canteen-events"

    # Unterhaltungs- und Wetter-Module in die dritte Kachel einordnen
    if "witz" in name or "zitat" in name or "wetter" in name or "weather" in name:
        return "local-messages"

    # Satire-, Fake-News- und statische Module in die vierte Kachel einordnen
    if "postillon" in name or "fake" in name or name == "static":
        return "fake-news"

    # Fallback für unbekannte Module
    return "it-security-news"


# Bestimmt den Dateipfad für die JSON-Konfiguration (Umgebungsvariable, /app/media oder Lokalpfad)
def resolve_default_ui_config_path() -> Path:
    """Ermittelt den Speicherpfad für UI-Konfigurationen (bevorzugt /app/media im Container)."""
    # 1. Expliziten Pfad aus Umgebungsvariable prüfen
    env_path = os.getenv("NEXUS_UI_CONFIG_PATH", "").strip()
    if env_path:
        return Path(env_path)

    # 2. Im Docker-Container beschreibbares /app/media-Verzeichnis bevorzugen
    media_dir = Path("/app/media")
    if media_dir.is_dir() and os.access(media_dir, os.W_OK):
        return media_dir / "nexus_ui_config.json"

    # 3. Fallback auf das Frontend-Verzeichnis für lokale Entwicklung/Tests
    return Path(__file__).resolve().parent.parent / "nexus_ui_config.json"


# Thread-sicherer Speicher für UI-Einstellungen in einer JSON-Datei mit In-Memory-Cache
class UIConfigStore:
    """
    Thread-sicherer JSON-Konfigurationsspeicher für Frontend-spezifische Einstellungen,
    die nicht im unveränderten PostgreSQL-Schema (db/01-init.sql) gespeichert sind.
    """

    # Initialisiert Pfad, Lock und Cache-Zustand
    def __init__(self, config_path: Path | str | None = None) -> None:
        self._path: Path = (
            Path(config_path) if config_path is not None else resolve_default_ui_config_path()
        )
        self._lock = threading.RLock()
        self._cached_stat: tuple[int, int] | None = None
        self._cached_state: dict[str, Any] = self._default_state()

    # Liefert eine frische Standard-Konfiguration zurück
    @staticmethod
    def _default_state() -> dict[str, Any]:
        return {
            "tile_configs": dict(DEFAULT_TILE_CONFIGS),
            "rotation_interval_sec": DEFAULT_ROTATION_INTERVAL_SEC,
            "crisis_config": {
                "is_active": False,
                "custom_message": "",
                "push_on_event": True,
                "updated_at": None,
            },
            "modules": {},
        }

    # Liest die JSON-Datei (mit mtime/size-Cache) und bereinigt alle Felder gegen Defaults
    def _read_state(self) -> dict[str, Any]:
        with self._lock:
            # Wenn noch keine Datei existiert, Standardzustand zurückgeben
            if not self._path.exists():
                self._cached_stat = None
                self._cached_state = self._default_state()
                return self._cached_state

            try:
                # Cache-Treffer prüfen, damit unveränderte Dateien nicht neu geparst werden
                stat = self._path.stat()
                stat_key = (stat.st_mtime_ns, stat.st_size)
                if self._cached_stat == stat_key:
                    return self._cached_state

                # Datei einlesen und JSON-Struktur prüfen
                raw_text = self._path.read_text(encoding="utf-8")
                parsed = json.loads(raw_text)
                if not isinstance(parsed, dict):
                    raise ValueError("UI-Konfigurationsdatei enthält kein JSON-Objekt.")

                # Kachel-Überschriften validieren und in den Zustand übernehmen
                state = self._default_state()
                if isinstance(parsed.get("tile_configs"), dict):
                    for slot_id, title in parsed["tile_configs"].items():
                        clean_slot = str(slot_id).strip()
                        clean_title = str(title).strip()
                        if clean_slot in DEFAULT_TILE_CONFIGS and clean_title:
                            state["tile_configs"][clean_slot] = clean_title[:120]

                # Kachel-Wechsel-Intervall validieren und in den Zustand übernehmen
                raw_rotation = parsed.get("rotation_interval_sec")
                if isinstance(raw_rotation, int) and not isinstance(raw_rotation, bool):
                    if MIN_ROTATION_INTERVAL_SEC <= raw_rotation <= MAX_ROTATION_INTERVAL_SEC:
                        state["rotation_interval_sec"] = raw_rotation

                # Krisen-Konfiguration sicher mit Standardwerten abgleichen
                if isinstance(parsed.get("crisis_config"), dict):
                    crisis_raw = parsed["crisis_config"]
                    state["crisis_config"] = {
                        "is_active": bool(crisis_raw.get("is_active", False)),
                        "custom_message": str(crisis_raw.get("custom_message") or ""),
                        "push_on_event": bool(crisis_raw.get("push_on_event", True)),
                        "updated_at": crisis_raw.get("updated_at"),
                    }

                # Modul-spezifische UI-Flags bereinigen und übernehmen
                if isinstance(parsed.get("modules"), dict):
                    modules_clean: dict[str, dict[str, Any]] = {}
                    for mod_name, mod_cfg in parsed["modules"].items():
                        if not isinstance(mod_cfg, dict):
                            continue
                        entry: dict[str, Any] = {}
                        slot_val = mod_cfg.get("target_slot")
                        if isinstance(slot_val, str) and slot_val in VALID_TARGET_SLOTS:
                            entry["target_slot"] = slot_val
                        if "push_on_event" in mod_cfg:
                            entry["push_on_event"] = bool(mod_cfg["push_on_event"])
                        if "is_crisis" in mod_cfg:
                            entry["is_crisis"] = bool(mod_cfg["is_crisis"])
                        if entry:
                            modules_clean[str(mod_name)] = entry
                    state["modules"] = modules_clean

                # Cache aktualisieren und bereinigten Zustand zurückgeben
                self._cached_stat = stat_key
                self._cached_state = state
                return state
            except Exception as exc:
                # Bei defekter JSON-Datei nicht abstürzen, sondern Defaults nutzen
                logger.warning(
                    "Konnte UI-Konfiguration '%s' nicht lesen, nutze Defaults: %s",
                    self._path,
                    exc,
                )
                return self._default_state()

    # Schreibt den Zustand atomar über eine temporäre Datei, um Datenverlust zu verhindern
    def _write_state(self, state: dict[str, Any]) -> None:
        with self._lock:
            # Zielverzeichnis anlegen und JSON serialisieren
            self._path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(state, ensure_ascii=False, indent=2)
            # Temporäre Datei im selben Verzeichnis erzeugen und atomar ersetzen
            fd, tmp_name = tempfile.mkstemp(
                prefix=".nexus_ui_cfg_",
                suffix=".tmp",
                dir=str(self._path.parent),
            )
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as handle:
                    handle.write(serialized)
                os.replace(tmp_name, self._path)
            except Exception:
                # Temporäre Datei bei Fehlern wieder aufräumen
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise

            # Cache auf den frisch geschriebenen Dateistand setzen
            stat = self._path.stat()
            self._cached_stat = (stat.st_mtime_ns, stat.st_size)
            self._cached_state = state

    # Gibt eine Kopie der aktuellen Kachel-Überschriften zurück
    def get_tile_configs(self) -> dict[str, str]:
        with self._lock:
            state = self._read_state()
            return dict(state["tile_configs"])

    # Aktualisiert die Kachel-Überschriften für gültige Slots und speichert sie
    def update_tile_configs(self, configs: dict[str, str]) -> dict[str, str]:
        with self._lock:
            state = self._read_state()
            tile_configs = dict(state["tile_configs"])
            for slot_id, title in configs.items():
                clean_slot = str(slot_id).strip()
                clean_title = str(title).strip()
                if clean_slot in DEFAULT_TILE_CONFIGS and clean_title:
                    tile_configs[clean_slot] = clean_title[:120]
            new_state = {**state, "tile_configs": tile_configs}
            self._write_state(new_state)
            return dict(tile_configs)

    # Gibt das konfigurierte Wechsel-Intervall pro Kachel in Sekunden zurück
    def get_rotation_interval_sec(self) -> int:
        with self._lock:
            state = self._read_state()
            return int(state.get("rotation_interval_sec", DEFAULT_ROTATION_INTERVAL_SEC))

    # Speichert das Wechsel-Intervall pro Kachel (geklammert auf 8..3600 Sekunden)
    def update_rotation_interval_sec(self, interval_sec: int) -> int:
        with self._lock:
            state = self._read_state()
            clamped = max(MIN_ROTATION_INTERVAL_SEC, min(MAX_ROTATION_INTERVAL_SEC, int(interval_sec)))
            new_state = {**state, "rotation_interval_sec": clamped}
            self._write_state(new_state)
            return clamped

    # Liest die aktuelle Krisen-Konfiguration als typisiertes Pydantic-Modell aus
    def get_crisis_config(self) -> CrisisConfigRecord:
        with self._lock:
            state = self._read_state()
            raw = state["crisis_config"]
            updated_at = self._parse_iso_datetime(raw.get("updated_at"))
            return CrisisConfigRecord(
                is_active=bool(raw.get("is_active", False)),
                custom_message=str(raw.get("custom_message") or ""),
                push_on_event=bool(raw.get("push_on_event", True)),
                updated_at=updated_at,
            )

    # Wendet Teil-Updates auf die Krisen-Konfiguration an und speichert bei Änderungen
    def update_crisis_config(self, update_data: CrisisConfigUpdate) -> CrisisConfigRecord:
        with self._lock:
            state = self._read_state()
            current = dict(state["crisis_config"])
            changed = False

            # Nur gesetzte Felder übernehmen
            if update_data.is_active is not None:
                current["is_active"] = bool(update_data.is_active)
                changed = True
            if update_data.custom_message is not None:
                current["custom_message"] = update_data.custom_message.strip()
                changed = True
            if update_data.push_on_event is not None:
                current["push_on_event"] = bool(update_data.push_on_event)
                changed = True

            # Zeitstempel aktualisieren und Datei neu schreiben, falls sich etwas geändert hat
            if changed:
                current["updated_at"] = datetime.now(timezone.utc).isoformat()
                new_state = {**state, "crisis_config": current}
                self._write_state(new_state)

            return self.get_crisis_config()

    # Liefert Ziel-Slot, Push-Verhalten und Krisen-Flag für ein bestimmtes Modul
    def get_module_ui_settings(
        self,
        module_name: str,
        display_title: str = "",
    ) -> tuple[str, bool, bool]:
        """Liefert (target_slot, push_on_event, is_crisis) für ein Modul."""
        with self._lock:
            state = self._read_state()
            mod_cfg = state["modules"].get(module_name, {})
            slot = mod_cfg.get("target_slot")
            if not isinstance(slot, str) or slot not in VALID_TARGET_SLOTS:
                slot = infer_default_target_slot(module_name, display_title)
            push_on_event = bool(mod_cfg.get("push_on_event", True))
            is_crisis = bool(mod_cfg.get("is_crisis", False))
            return slot, push_on_event, is_crisis

    # Aktualisiert die UI-Optionen eines Moduls und meldet zurück, ob eine Änderung vorlag
    def update_module_ui_settings(
        self,
        module_name: str,
        *,
        target_slot: str | None = None,
        push_on_event: bool | None = None,
        is_crisis: bool | None = None,
    ) -> bool:
        """Speichert Frontend-spezifische Modul-Optionen und gibt zurück, ob etwas geändert wurde."""
        with self._lock:
            state = self._read_state()
            modules = {k: dict(v) for k, v in state["modules"].items()}
            mod_cfg = dict(modules.get(module_name, {}))
            changed = False

            # Ziel-Slot validieren und bei Abweichung aktualisieren
            if target_slot is not None:
                clean_slot = target_slot.strip()
                if clean_slot not in VALID_TARGET_SLOTS:
                    raise ValueError(f"Ungültiger target_slot: '{clean_slot}'.")
                if mod_cfg.get("target_slot") != clean_slot:
                    mod_cfg["target_slot"] = clean_slot
                    changed = True

            # Push-Verhalten bei Änderung übernehmen
            if push_on_event is not None:
                if mod_cfg.get("push_on_event") is not bool(push_on_event):
                    mod_cfg["push_on_event"] = bool(push_on_event)
                    changed = True

            # Krisen-Flag bei Änderung übernehmen
            if is_crisis is not None:
                if mod_cfg.get("is_crisis") is not bool(is_crisis):
                    mod_cfg["is_crisis"] = bool(is_crisis)
                    changed = True

            # Nur bei tatsächlicher Änderung in die Datei schreiben
            if changed:
                modules[module_name] = mod_cfg
                new_state = {**state, "modules": modules}
                self._write_state(new_state)

            return changed

    # Prüft schnell, ob für ein Modul SSE-Updates ausgelöst werden sollen
    def is_push_enabled(self, module_name: str) -> bool:
        """Prüft, ob für ein Modul sofortige SSE-Pushes aktiviert sind."""
        with self._lock:
            state = self._read_state()
            mod_cfg = state["modules"].get(module_name, {})
            return bool(mod_cfg.get("push_on_event", True))

    # Wandelt einen ISO-Datumsstring sicher in ein datetime-Objekt um (oder None)
    @staticmethod
    def _parse_iso_datetime(value: object) -> datetime | None:
        if isinstance(value, datetime):
            return value
        if isinstance(value, str) and value.strip():
            try:
                return datetime.fromisoformat(value)
            except ValueError:
                return None
        return None
