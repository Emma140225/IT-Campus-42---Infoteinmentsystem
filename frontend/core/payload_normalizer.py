# payload_normalizer.py
# @SvSe

# Imports für Zeitstempel und die internen Payload-Modelle laden
from __future__ import annotations

from datetime import datetime

from .models import (
    AlertItem,
    AlertPayload,
    AlertSeverity,
    JsonObject,
    JsonValue,
    KeyValuePayload,
    ListItem,
    ListPayload,
    MetricPayload,
    NormalizedModulePayload,
    PayloadValidationError,
)

# Mapping für abweichende Key-Namen aus älteren Seed-Payloads
_SEED_METRIC_LABELS: dict[str, str] = {
    "humidity": "Luftfeuchte",
    "forecast": "Vorhersage",
    "wind": "Wind",
    "pressure": "Luftdruck",
}

# Zulässige Schweregrade für Warnmeldungen
_VALID_SEVERITIES: tuple[AlertSeverity, ...] = (
    "Minor",
    "Moderate",
    "Severe",
    "Extreme",
)


# Wandelt beliebige JSON-Werte sicher in einen getrimmten String oder den Fallback-Wert um
def _as_clean_string(value: JsonValue, fallback: str = "") -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    return text if text else fallback


# Prüft, ob ein Wert eine gültige lokale oder HTTP(S)-Bild-URL ist
def _as_optional_media_url(value: JsonValue) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    # Nur sichere/bekannte Pfad-Präfixe zulassen
    if cleaned.startswith(("/media/", "/static/", "https://", "http://")):
        return cleaned
    return None


# Liest den Aktualisierungszeitstempel aus dem Payload oder nutzt fetched_at als Fallback
def _extract_updated_at(raw_payload: JsonObject, fallback_fetched_at: datetime) -> str:
    raw_updated = raw_payload.get("updated_at")
    if isinstance(raw_updated, str) and raw_updated.strip():
        return raw_updated.strip()
    return fallback_fetched_at.isoformat()


# Normalisiert die Warnstufe (case-insensitive) auf einen erlaubten AlertSeverity-Wert
def _normalize_severity(raw_severity: JsonValue) -> AlertSeverity:
    candidate = _as_clean_string(raw_severity, fallback="Minor")
    for allowed in _VALID_SEVERITIES:
        if candidate.lower() == allowed.lower():
            return allowed
    return "Minor"


# Normalisiert ein Listen-Payload und unterstützt dabei sowohl neue als auch ältere Feldnamen
def _normalize_list_payload(raw_payload: JsonObject, updated_at: str) -> ListPayload:
    raw_items = raw_payload.get("items")
    normalized_items: list[ListItem] = []

    # Alle gültigen Listeneinträge durchlaufen und in ListItem-Objekte umwandeln
    if isinstance(raw_items, list):
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            # Haupttext aus verschiedenen möglichen Schlüsseln lesen
            primary = _as_clean_string(
                entry.get("primary") or entry.get("title") or entry.get("primary_text")
            )
            if not primary:
                continue
            # Zusatztext, Badge und optionale Bild-URL extrahieren
            secondary = _as_clean_string(
                entry.get("secondary")
                or entry.get("subtitle")
                or entry.get("secondary_text")
            )
            badge = _as_clean_string(entry.get("badge"))
            image_url = _as_optional_media_url(entry.get("image_url"))
            normalized_items.append(
                ListItem(
                    primary=primary,
                    secondary=secondary,
                    badge=badge,
                    image_url=image_url,
                )
            )

    # Fertiges ListPayload-Modell zurückgeben
    return ListPayload(
        items=normalized_items,
        image_url=_as_optional_media_url(raw_payload.get("image_url")),
        updated_at=updated_at,
    )


# Normalisiert ein Warn-Payload (entweder als Liste unter "alerts" oder als flaches Einzelobjekt)
def _normalize_alert_payload(
    raw_payload: JsonObject,
    module_name: str,
    updated_at: str,
) -> AlertPayload:
    alerts: list[AlertItem] = []
    raw_alerts = raw_payload.get("alerts")

    # Fall 1: Mehrere Warnungen in einer Liste
    if isinstance(raw_alerts, list):
        for idx, entry in enumerate(raw_alerts, start=1):
            if not isinstance(entry, dict):
                continue
            headline = _as_clean_string(entry.get("headline"))
            if not headline:
                continue
            alerts.append(
                AlertItem(
                    id=_as_clean_string(entry.get("id"), fallback=f"{module_name}-{idx}"),
                    headline=headline,
                    description=_as_clean_string(entry.get("description")),
                    severity=_normalize_severity(entry.get("severity")),
                    area=_as_clean_string(entry.get("area")),
                    image_url=_as_optional_media_url(entry.get("image_url")),
                )
            )
    else:
        # Fall 2: Einzelne flache Warnmeldung direkt auf Root-Ebene des Payloads
        flat_headline = _as_clean_string(raw_payload.get("headline"))
        if flat_headline:
            alerts.append(
                AlertItem(
                    id=_as_clean_string(raw_payload.get("id"), fallback=f"{module_name}-1"),
                    headline=flat_headline,
                    description=_as_clean_string(raw_payload.get("description")),
                    severity=_normalize_severity(raw_payload.get("severity")),
                    area=_as_clean_string(raw_payload.get("area")),
                    image_url=_as_optional_media_url(raw_payload.get("image_url")),
                )
            )

    # Kritisch-Flag entweder explizit übernehmen oder aus schweren Meldungen ableiten
    explicit_critical = raw_payload.get("has_critical") is True
    derived_critical = any(item.severity in ("Severe", "Extreme") for item in alerts)
    has_critical = explicit_critical or derived_critical

    # Fertiges AlertPayload-Modell zurückgeben
    return AlertPayload(
        has_critical=has_critical,
        alerts=alerts,
        image_url=_as_optional_media_url(raw_payload.get("image_url")),
        updated_at=updated_at,
    )


# Normalisiert ein Kennzahlen-Payload (z. B. Wetterdaten mit Hauptwert und Nebenwerten)
def _normalize_metric_payload(raw_payload: JsonObject, updated_at: str) -> MetricPayload:
    # Hauptwert und Beschriftung aus Standard- oder Seed-Feldern lesen
    primary_value = _as_clean_string(
        raw_payload.get("value") or raw_payload.get("temperature"),
        fallback="—",
    )
    primary_label = _as_clean_string(
        raw_payload.get("label") or raw_payload.get("condition")
    )

    # Nebenwerte entweder aus "sub_metrics" oder aus übrigen flachen Feldern sammeln
    sub_metrics: dict[str, str] = {}
    raw_sub = raw_payload.get("sub_metrics")
    if isinstance(raw_sub, dict):
        for metric_key, metric_val in raw_sub.items():
            clean_val = _as_clean_string(metric_val)
            if clean_val:
                sub_metrics[str(metric_key)] = clean_val
    else:
        # Bekannte Metadaten-Schlüssel beim Einsammeln der Nebenwerte überspringen
        reserved_keys = {
            "layout",
            "value",
            "temperature",
            "label",
            "condition",
            "image_url",
            "updated_at",
        }
        for key, raw_val in raw_payload.items():
            if key in reserved_keys or isinstance(raw_val, (dict, list)):
                continue
            clean_val = _as_clean_string(raw_val)
            if clean_val:
                display_key = _SEED_METRIC_LABELS.get(key, key)
                sub_metrics[display_key] = clean_val

    # Fertiges MetricPayload-Modell zurückgeben
    return MetricPayload(
        value=primary_value,
        label=primary_label,
        sub_metrics=sub_metrics,
        image_url=_as_optional_media_url(raw_payload.get("image_url")),
        updated_at=updated_at,
    )


# Normalisiert ein Schlüssel-Wert-Payload aus "pairs" (Dict) oder "entries" (Liste)
def _normalize_key_value_payload(raw_payload: JsonObject, updated_at: str) -> KeyValuePayload:
    pairs: dict[str, str] = {}
    raw_pairs = raw_payload.get("pairs")
    raw_entries = raw_payload.get("entries")

    # Variante 1: Schlüssel-Wert-Paare direkt als Dictionary
    if isinstance(raw_pairs, dict):
        for key, value in raw_pairs.items():
            clean_key = str(key).strip()
            clean_value = _as_clean_string(value)
            if clean_key and clean_value:
                pairs[clean_key] = clean_value
    # Variante 2: Liste von Objekten mit "key" und "value"
    elif isinstance(raw_entries, list):
        for entry in raw_entries:
            if not isinstance(entry, dict):
                continue
            clean_key = _as_clean_string(entry.get("key"))
            clean_value = _as_clean_string(entry.get("value"))
            if clean_key and clean_value:
                pairs[clean_key] = clean_value

    # Fertiges KeyValuePayload-Modell zurückgeben
    return KeyValuePayload(
        pairs=pairs,
        image_url=_as_optional_media_url(raw_payload.get("image_url")),
        updated_at=updated_at,
    )


# Zentrale Einstiegsfunktion: Wählt anhand von "layout" den passenden Normalizer
def normalize_module_payload(
    raw_payload: JsonObject,
    module_name: str,
    fallback_fetched_at: datetime,
) -> NormalizedModulePayload:
    """
    Validiert den JSONB-Payload aus module_data und gleicht Unterschiede
    zwischen Seed-Daten und backend/core/models.py automatisch aus.
    """
    # Layout-Typ und Zeitstempel aus den Rohdaten ermitteln
    layout_value = _as_clean_string(raw_payload.get("layout")).lower()
    updated_at = _extract_updated_at(raw_payload, fallback_fetched_at)

    # Passende Normalisierungsfunktion je nach Layout aufrufen
    if layout_value == "list":
        return _normalize_list_payload(raw_payload, updated_at)
    if layout_value == "alert":
        return _normalize_alert_payload(raw_payload, module_name, updated_at)
    if layout_value == "metric":
        return _normalize_metric_payload(raw_payload, updated_at)
    if layout_value == "key_value":
        return _normalize_key_value_payload(raw_payload, updated_at)

    # Unbekanntes oder fehlendes Layout als Validierungsfehler melden
    raise PayloadValidationError(
        f"Modul '{module_name}' enthält ein unbekanntes oder fehlendes layout: '{layout_value}'."
    )
