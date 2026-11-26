# models.py
# @M.Volkmer

from datetime import datetime
from typing import List, Literal, Union
from pydantic import BaseModel, Field


class ListItem(BaseModel):
    """Einzelner Eintrag für Listen-Kacheln (z. B. VGN-Abfahrten, RSS-News)."""
    primary: str          # Hauptzeile, z. B. "Linie U2 - Röthenbach"
    secondary: str = ""   # Zusatzinfo, z. B. "in 4 Min. (Gleis 1)"
    badge: str = ""       # Kurzes Label/Icon-Kürzel, z. B. "U2" oder "IT"
    image_url: str | None = None


class ListPayload(BaseModel):
    layout: Literal["list"] = "list"                                            # stellt sicher, dass das Feld niemals überschrieben wird
    items: List[ListItem] = Field(default_factory=list)                         # jede Liste bekommt seinen eigenen Liste
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat()) # macht aus dem Datumsobjekt einen sauberen Text-String für JSON
    image_url: str | None = None


class AlertItem(BaseModel):
    """Einzelne Warnmeldung (z. B. BBK NINA / Bundeswarndienst)."""
    id: str
    headline: str
    description: str
    severity: Literal["Minor", "Moderate", "Severe", "Extreme"]
    area: str = ""
    image_url: str | None = None


class AlertPayload(BaseModel):  # prüft beim Bauen des Payloads, ob mindestens eine Warnung Severe oder Extreme ist
    layout: Literal["alert"] = "alert"
    has_critical: bool = False  # True bei Severe/Extreme -> triggert Warn-Overlay
    alerts: List[AlertItem] = Field(default_factory=list)
    image_url: str | None = None
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())

#Klasse kann auch für das Wetter Modul benutzt werden
class MetricPayload(BaseModel):
    """Kennzahlen-Kachel (z. B. aktuelles Wetter in Nürnberg)."""
    layout: Literal["metric"] = "metric"
    value: str            # Hauptwert, z. B. "6 °C"
    label: str            # Beschreibung, z. B. "Bewölkt"
    sub_metrics: dict[str, str] = Field(default_factory=dict)
    image_url: str | None = None
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())

#Klasse kann auch für das Wetter Modul benutzt werden
class KeyValuePayload(BaseModel):
    """Schlüssel-Wert-Kachel (z. B. Server-Status oder Etagen-Infos)."""
    layout: Literal["key_value"] = "key_value"
    pairs: dict[str, str] = Field(default_factory=dict)
    image_url: str | None = None
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())


# Verbindlicher Rückgabetyp für alle API-Module
ModulePayload = Union[ListPayload, AlertPayload, MetricPayload, KeyValuePayload]    # Jedes Modul darf eines dieser vier Formate zurückgeben – aber nichts anderes