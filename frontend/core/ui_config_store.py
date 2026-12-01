# ui_config_store.py
# @SvSe
# Dateibasierter Speicher für Frontend-UI-Konfigurationen (Kachel-Titel, Krisen-Ticker,
# Modul-Slot-Zuordnung, Push- und Krisen-Flags), ohne dass db/01-init.sql geändert werden muss.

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

logger = logging.getLogger(__name__)

VALID_TARGET_SLOTS: tuple[str, ...] = (
    "it-security-news",
    "canteen-events",
    "local-messages",
    "fake-news",
)

DEFAULT_TILE_CONFIGS: dict[str, str] = {
    "it-security-news": "IT-Sicherheit & News",
    "canteen-events": "Essensplan & Haustermine",
    "local-messages": "Lokale Meldungen",
    "fake-news": "Fake News",
}


def infer_default_target_slot(module_name: str, display_title: str = "") -> str:
    """Leitet die Standard-Kachel eines Moduls anhand seines Namens oder Titels ab."""
    name = module_name.lower()
    title = display_title.lower()

    if (
        "bsi" in name
        or "cert" in name
        or "sicherheit" in title
        or "heise" in name
        or "it-news" in name
        or "nina" in name
        or "bundeswarndienst" in name
    ):
        return "it-security-news"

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

    if "witz" in name or "zitat" in name or "wetter" in name or "weather" in name:
        return "local-messages"

    if "postillon" in name or "fake" in name or name == "static":
        return "fake-news"

    return "it-security-news"


def resolve_default_ui_config_path() -> Path:
    """Ermittelt den Speicherpfad für UI-Konfigurationen (bevorzugt /app/media im Container)."""
    env_path = os.getenv("NEXUS_UI_CONFIG_PATH", "").strip()
    if env_path:
        return Path(env_path)

    media_dir = Path("/app/media")
    if media_dir.is_dir() and os.access(media_dir, os.W_OK):
        return media_dir / "nexus_ui_config.json"

    return Path(__file__).resolve().parent.parent / "nexus_ui_config.json"


class UIConfigStore:
    """
    Thread-sicherer JSON-Konfigurationsspeicher für Frontend-spezifische Einstellungen,
    die nicht im unveränderten PostgreSQL-Schema (db/01-init.sql) gespeichert sind.
    """

    def __init__(self, config_path: Path | str | None = None) -> None:
        self._path: Path = (
            Path(config_path) if config_path is not None else resolve_default_ui_config_path()
        )
        self._lock = threading.RLock()
        self._cached_stat: tuple[int, int] | None = None
        self._cached_state: dict[str, Any] = self._default_state()

    @staticmethod
    def _default_state() -> dict[str, Any]:
        return {
            "tile_configs": dict(DEFAULT_TILE_CONFIGS),
            "crisis_config": {
                "is_active": False,
                "custom_message": "",
                "push_on_event": True,
                "updated_at": None,
            },
            "modules": {},
        }

    def _read_state(self) -> dict[str, Any]:
        with self._lock:
            if not self._path.exists():
                self._cached_stat = None
                self._cached_state = self._default_state()
                return self._cached_state

            try:
                stat = self._path.stat()
                stat_key = (stat.st_mtime_ns, stat.st_size)
                if self._cached_stat == stat_key:
                    return self._cached_state

                raw_text = self._path.read_text(encoding="utf-8")
                parsed = json.loads(raw_text)
                if not isinstance(parsed, dict):
                    raise ValueError("UI-Konfigurationsdatei enthält kein JSON-Objekt.")

                state = self._default_state()
                if isinstance(parsed.get("tile_configs"), dict):
                    for slot_id, title in parsed["tile_configs"].items():
                        clean_slot = str(slot_id).strip()
                        clean_title = str(title).strip()
                        if clean_slot in VALID_TARGET_SLOTS and clean_title:
                            state["tile_configs"][clean_slot] = clean_title[:120]

                if isinstance(parsed.get("crisis_config"), dict):
                    crisis_raw = parsed["crisis_config"]
                    state["crisis_config"] = {
                        "is_active": bool(crisis_raw.get("is_active", False)),
                        "custom_message": str(crisis_raw.get("custom_message") or ""),
                        "push_on_event": bool(crisis_raw.get("push_on_event", True)),
                        "updated_at": crisis_raw.get("updated_at"),
                    }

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

                self._cached_stat = stat_key
                self._cached_state = state
                return state
            except Exception as exc:
                logger.warning(
                    "Konnte UI-Konfiguration '%s' nicht lesen, nutze Defaults: %s",
                    self._path,
                    exc,
                )
                return self._default_state()

    def _write_state(self, state: dict[str, Any]) -> None:
        with self._lock:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(state, ensure_ascii=False, indent=2)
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
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass
                raise

            stat = self._path.stat()
            self._cached_stat = (stat.st_mtime_ns, stat.st_size)
            self._cached_state = state

    def get_tile_configs(self) -> dict[str, str]:
        with self._lock:
            state = self._read_state()
            return dict(state["tile_configs"])

    def update_tile_configs(self, configs: dict[str, str]) -> dict[str, str]:
        with self._lock:
            state = self._read_state()
            tile_configs = dict(state["tile_configs"])
            for slot_id, title in configs.items():
                clean_slot = str(slot_id).strip()
                clean_title = str(title).strip()
                if clean_slot in VALID_TARGET_SLOTS and clean_title:
                    tile_configs[clean_slot] = clean_title[:120]
            new_state = {**state, "tile_configs": tile_configs}
            self._write_state(new_state)
            return dict(tile_configs)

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

    def update_crisis_config(self, update_data: CrisisConfigUpdate) -> CrisisConfigRecord:
        with self._lock:
            state = self._read_state()
            current = dict(state["crisis_config"])
            changed = False

            if update_data.is_active is not None:
                current["is_active"] = bool(update_data.is_active)
                changed = True
            if update_data.custom_message is not None:
                current["custom_message"] = update_data.custom_message.strip()
                changed = True
            if update_data.push_on_event is not None:
                current["push_on_event"] = bool(update_data.push_on_event)
                changed = True

            if changed:
                current["updated_at"] = datetime.now(timezone.utc).isoformat()
                new_state = {**state, "crisis_config": current}
                self._write_state(new_state)

            return self.get_crisis_config()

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

            if target_slot is not None:
                clean_slot = target_slot.strip()
                if clean_slot not in VALID_TARGET_SLOTS:
                    raise ValueError(f"Ungültiger target_slot: '{clean_slot}'.")
                if mod_cfg.get("target_slot") != clean_slot:
                    mod_cfg["target_slot"] = clean_slot
                    changed = True

            if push_on_event is not None:
                if mod_cfg.get("push_on_event") is not bool(push_on_event):
                    mod_cfg["push_on_event"] = bool(push_on_event)
                    changed = True

            if is_crisis is not None:
                if mod_cfg.get("is_crisis") is not bool(is_crisis):
                    mod_cfg["is_crisis"] = bool(is_crisis)
                    changed = True

            if changed:
                modules[module_name] = mod_cfg
                new_state = {**state, "modules": modules}
                self._write_state(new_state)

            return changed

    def is_push_enabled(self, module_name: str) -> bool:
        """Prüft, ob für ein Modul sofortige SSE-Pushes aktiviert sind."""
        with self._lock:
            state = self._read_state()
            mod_cfg = state["modules"].get(module_name, {})
            return bool(mod_cfg.get("push_on_event", True))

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
