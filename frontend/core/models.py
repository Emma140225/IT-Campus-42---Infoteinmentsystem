# models.py
# @SvSe

# Standard-Module für Datum/Zeit, Typ-Definitionen und Pydantic-Datenmodelle laden
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Literal, TypeAlias

from pydantic import BaseModel, ConfigDict, Field

# Typ-Aliase für beliebige JSON-Strukturen und erlaubte Kategorien/Warnstufen
JsonPrimitive: TypeAlias = str | int | float | bool | None
JsonValue: TypeAlias = JsonPrimitive | list["JsonValue"] | dict[str, "JsonValue"]
JsonObject: TypeAlias = dict[str, JsonValue]

AlertSeverity: TypeAlias = Literal["Minor", "Moderate", "Severe", "Extreme"]
StaticEntryCategory: TypeAlias = Literal["birthday", "announcement", "info"]


# Basis-Fehlerklasse für alle eigenen Ausnahmen im DB-Manager
class NexusDBManagerError(Exception):
    # Basisklasse für Fehler im NexusDBManager
    pass


# Rückwärtskompatibler Alias für den alten Fehlernamen
DataExtractorError = NexusDBManagerError


# Fehlerklasse für fehlgeschlagene Datenbankverbindungen oder SQL-Transaktionen
class DatabaseConnectionError(NexusDBManagerError):
    # Wird bei Verbindungs- oder Transaktionsfehlern mit PostgreSQL geworfen
    pass


# Fehlerklasse, wenn ein gesuchtes Modul oder ein Eintrag nicht gefunden wurde
class RecordNotFoundError(NexusDBManagerError):
    # Wird geworfen, wenn ein gesuchtes Modul oder ein Eintrag nicht existiert
    pass


# Fehlerklasse für ungültige oder unerwartete JSONB-Nutzdaten
class PayloadValidationError(NexusDBManagerError):
    # Wird bei fehlerhaften oder unbekannten JSONB-Payloads geworfen
    pass


# Hilfsfunktion: Erzeugt den aktuellen Zeitstempel im UTC-ISO-Format als Standardwert
def _current_utc_iso_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat()


# Datenmodell für einen einzelnen Eintrag innerhalb einer Listen-Kachel
class ListItem(BaseModel):
    # Einzelner Eintrag für Listen-Kacheln (z. B. VGN-Abfahrten, BSI, RSS-News)

    model_config = ConfigDict(frozen=True)

    primary: str = Field(min_length=1)
    secondary: str = ""
    badge: str = ""
    image_url: str | None = None


# Datenmodell für eine komplette Listen-Kachel inkl. Zeitstempel und optionalem Bild
class ListPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    layout: Literal["list"] = "list"
    items: list[ListItem] = Field(default_factory=list)
    image_url: str | None = None
    updated_at: str = Field(default_factory=_current_utc_iso_timestamp)


# Datenmodell für eine einzelne Warnmeldung (z. B. Katastrophenschutz)
class AlertItem(BaseModel):
    # Einzelne Warnmeldung (z. B. BBK NINA)

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1)
    headline: str = Field(min_length=1)
    description: str = ""
    severity: AlertSeverity = "Minor"
    area: str = ""
    image_url: str | None = None


# Datenmodell für eine Warn-Kachel mit Liste von Meldungen und Kritikalitäts-Flag
class AlertPayload(BaseModel):
    model_config = ConfigDict(frozen=True)

    layout: Literal["alert"] = "alert"
    has_critical: bool = False
    alerts: list[AlertItem] = Field(default_factory=list)
    image_url: str | None = None
    updated_at: str = Field(default_factory=_current_utc_iso_timestamp)


# Datenmodell für eine Kennzahlen-Kachel (Hauptwert, Label und Nebenwerte)
class MetricPayload(BaseModel):
    # Kennzahlen-Kachel (z. B. Wetter)

    model_config = ConfigDict(frozen=True)

    layout: Literal["metric"] = "metric"
    value: str = Field(min_length=1)
    label: str = ""
    sub_metrics: dict[str, str] = Field(default_factory=dict)
    image_url: str | None = None
    updated_at: str = Field(default_factory=_current_utc_iso_timestamp)


# Datenmodell für eine Schlüssel-Wert-Kachel (z. B. Status-Übersichten)
class KeyValuePayload(BaseModel):
    # Schlüssel-Wert-Kachel (z. B. Campus-Status)

    model_config = ConfigDict(frozen=True)

    layout: Literal["key_value"] = "key_value"
    pairs: dict[str, str] = Field(default_factory=dict)
    image_url: str | None = None
    updated_at: str = Field(default_factory=_current_utc_iso_timestamp)


# Vereinigungstyp für alle gültigen normalisierten Modul-Payloads
NormalizedModulePayload: TypeAlias = (
    ListPayload | AlertPayload | MetricPayload | KeyValuePayload
)


# Datensatz einer aktiven Monitor-Kachel inkl. Layout- und Slot-Zuordnung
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


# Datensatz für einen historischen Ringpuffer-Eintrag eines Moduls
class HistoricalSlotRecord(BaseModel):
    # Einzelner Ringpuffer-Slot aus module_data (0..2)

    model_config = ConfigDict(frozen=True)

    module_name: str
    slot: int = Field(ge=0, le=2)
    payload: NormalizedModulePayload
    fetched_at: datetime


# Vollständige Konfiguration eines Moduls für das Admin-Dashboard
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


# Eingabemodell für Teil-Aktualisierungen der Modul-Konfiguration über die API
class ModuleConfigUpdate(BaseModel):
    # Teil-Update für Modul-Einstellungen über /admin

    model_config = ConfigDict(frozen=True)

    display_title: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None
    display_order: int | None = Field(default=None, ge=0, le=32767)
    poll_interval_sec: int | None = Field(default=None, ge=10)
    target_slot: Literal[
        "it-security-news",
        "canteen-events",
        "local-messages",
        "fake-news",
        "banner",
    ] | None = None
    push_on_event: bool | None = None
    is_crisis: bool | None = None


# Datensatz für einen statischen Eintrag aus der Datenbank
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


# Eingabemodell zum Erstellen eines neuen statischen Eintrags
class StaticEntryCreate(BaseModel):
    # Eingabedaten zum Anlegen eines neuen Eintrags in static_entries

    model_config = ConfigDict(frozen=True)

    category: StaticEntryCategory
    title: str = Field(min_length=1, max_length=150)
    content: str = Field(min_length=1)
    valid_from: date | None = None
    valid_until: date | None = None
    is_active: bool = True


# Eingabemodell für Teil-Aktualisierungen bestehender statischer Einträge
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


# Datensatz für eine konfigurierte Kachel-Überschrift
class TileConfigRecord(BaseModel):
    # Konfigurierte Kachel-Überschrift aus tile_configs
    model_config = ConfigDict(frozen=True)

    slot_id: str = Field(min_length=1, max_length=32)
    title: str = Field(min_length=1, max_length=120)


# Datensatz für die globale Krisen- und Eilmeldungs-Konfiguration
class CrisisConfigRecord(BaseModel):
    # Globale Krisen- und Eilmeldungs-Konfiguration aus crisis_config
    model_config = ConfigDict(frozen=True)

    is_active: bool = False
    custom_message: str = ""
    push_on_event: bool = True
    updated_at: datetime | None = None


# Eingabemodell zum Aktualisieren der globalen Krisen-Konfiguration
class CrisisConfigUpdate(BaseModel):
    # Update für Krisen- und Eilmeldungs-Konfiguration
    model_config = ConfigDict(frozen=True)

    is_active: bool | None = None
    custom_message: str | None = None
    push_on_event: bool | None = None


# Konfiguration für das Kachel-Wechsel-Intervall (Sekunden pro Kachel bei automatischem Versatz)
class RotationConfigPayload(BaseModel):
    """Konfiguration des Kachel-Wechsel-Intervalls in Sekunden."""

    model_config = ConfigDict(frozen=True)

    rotation_interval_sec: int = Field(default=60, ge=8, le=3600)

