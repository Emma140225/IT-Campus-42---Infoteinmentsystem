# models.py
# @SvSe

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

JsonPrimitive: TypeAlias = str | int | float | bool | None
JsonValue: TypeAlias = JsonPrimitive | list["JsonValue"] | dict[str, "JsonValue"]
JsonObject: TypeAlias = dict[str, JsonValue]

AlertSeverity: TypeAlias = Literal["Minor", "Moderate", "Severe", "Extreme"]
StaticEntryCategory: TypeAlias = Literal["birthday", "announcement", "info"]


class NexusDBManagerError(Exception):
    # Basisklasse für Fehler im NexusDBManager
    pass


DataExtractorError = NexusDBManagerError


class DatabaseConnectionError(NexusDBManagerError):
    # Wird bei Verbindungs- oder Transaktionsfehlern mit PostgreSQL geworfen
    pass


class RecordNotFoundError(NexusDBManagerError):
    # Wird geworfen, wenn ein gesuchtes Modul oder ein Eintrag nicht existiert
    pass


class PayloadValidationError(NexusDBManagerError):
    # Wird bei fehlerhaften oder unbekannten JSONB-Payloads geworfen
    pass


def _current_utc_iso_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


class ListItem(BaseModel):
    # Einzelner Eintrag für Listen-Kacheln (z. B. VGN-Abfahrten, BSI, RSS-News)

    model_config = ConfigDict(frozen=True)

    primary: str = Field(min_length=1)
    secondary: str = ""
    badge: str = ""
    image_url: str | None = None


class ListPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    layout: Literal["list"] = "list"
    items: list[ListItem] = Field(default_factory=list)
    image_url: str | None = None
    updated_at: str = Field(default_factory=_current_utc_iso_timestamp)


class AlertItem(BaseModel):
    # Einzelne Warnmeldung (z. B. BBK NINA)

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    headline: str = Field(min_length=1)
    description: str = ""
    severity: AlertSeverity = "Minor"
    area: str = ""
    image_url: str | None = None


class AlertPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    layout: Literal["alert"] = "alert"
    has_critical: bool = False
    alerts: list[AlertItem] = Field(default_factory=list)
    image_url: str | None = None
    updated_at: str = Field(default_factory=_current_utc_iso_timestamp)


class MetricPayload(BaseModel):
    # Kennzahlen-Kachel (z. B. Wetter)

    model_config = ConfigDict(frozen=True)

    layout: Literal["metric"] = "metric"
    value: str = Field(min_length=1)
    label: str = ""
    sub_metrics: dict[str, str] = Field(default_factory=dict)
    image_url: str | None = None
    updated_at: str = Field(default_factory=_current_utc_iso_timestamp)


class KeyValuePayload(BaseModel):
    # Schlüssel-Wert-Kachel (z. B. Campus-Status)

    model_config = ConfigDict(frozen=True)

    layout: Literal["key_value"] = "key_value"
    pairs: dict[str, str] = Field(default_factory=dict)
    image_url: str | None = None
    updated_at: str = Field(default_factory=_current_utc_iso_timestamp)


NormalizedModulePayload: TypeAlias = (
    ListPayload | AlertPayload | MetricPayload | KeyValuePayload
)


class MonitorTileRecord(BaseModel):
    # Aktive Kachel aus der View v_active_monitor_tiles

    model_config = ConfigDict(frozen=True)

    module_name: str
    display_title: str
    display_order: int = Field(default=100, ge=0, le=32767)
    target_slot: str = "it-security-news"
    current_slot: int = Field(ge=0, le=2)
    is_crisis: bool = False
    push_on_event: bool = True
    payload: NormalizedModulePayload
    fetched_at: datetime


class HistoricalSlotRecord(BaseModel):
    # Einzelner Ringpuffer-Slot aus module_data (0..2)

    model_config = ConfigDict(frozen=True)

    module_name: str
    slot: int = Field(ge=0, le=2)
    payload: NormalizedModulePayload
    fetched_at: datetime


class ModuleConfigRecord(BaseModel):
    # Steuerungsdatensatz eines Moduls aus der Tabelle modules

    model_config = ConfigDict(frozen=True)

    module_name: str
    display_title: str
    is_active: bool
    display_order: int = Field(default=100, ge=0, le=32767)
    poll_interval_sec: int = Field(default=3600, ge=10)
    target_slot: str = "it-security-news"
    push_on_event: bool = True
    is_crisis: bool = False
    current_slot: int = Field(ge=0, le=2)
    updated_at: datetime


class ModuleConfigUpdate(BaseModel):
    # Teil-Update für Modul-Einstellungen über /admin

    model_config = ConfigDict(frozen=True)

    display_title: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None
    display_order: int | None = Field(default=None, ge=0, le=32767)
    poll_interval_sec: int | None = Field(default=None, ge=10)
    target_slot: Literal["it-security-news", "canteen-events", "local-messages", "fake-news"] | None = None
    push_on_event: bool | None = None
    is_crisis: bool | None = None


class StaticEntryRecord(BaseModel):
    # Manuell gepflegter Eintrag aus static_entries (Geburtstage / Hinweise)

    model_config = ConfigDict(frozen=True)

    id: int
    category: StaticEntryCategory
    title: str
    content: str
    valid_from: date
    valid_until: date | None
    is_active: bool
    created_at: datetime


class StaticEntryCreate(BaseModel):
    # Eingabedaten zum Anlegen eines neuen Eintrags in static_entries

    model_config = ConfigDict(frozen=True)

    category: StaticEntryCategory
    title: str = Field(min_length=1, max_length=150)
    content: str = Field(min_length=1)
    valid_from: date | None = None
    valid_until: date | None = None
    is_active: bool = True


class StaticEntryUpdate(BaseModel):
    # Teil-Update für bestehende Einträge in static_entries

    model_config = ConfigDict(frozen=True)

    category: StaticEntryCategory | None = None
    title: str | None = Field(default=None, min_length=1, max_length=150)
    content: str | None = Field(default=None, min_length=1)
    valid_from: date | None = None
    valid_until: date | None = None
    clear_valid_until: bool = False
    is_active: bool | None = None


class TileConfigRecord(BaseModel):
    # Konfigurierte Kachel-Überschrift aus tile_configs
    model_config = ConfigDict(frozen=True)

    slot_id: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=1, max_length=120)


class CrisisConfigRecord(BaseModel):
    # Globale Krisen- und Eilmeldungs-Konfiguration aus crisis_config
    model_config = ConfigDict(frozen=True)

    is_active: bool = False
    custom_message: str = ""
    push_on_event: bool = True
    updated_at: datetime | None = None


class CrisisConfigUpdate(BaseModel):
    # Update für Krisen- und Eilmeldungs-Konfiguration
    model_config = ConfigDict(frozen=True)

    is_active: bool | None = None
    custom_message: str | None = None
    push_on_event: bool | None = None

