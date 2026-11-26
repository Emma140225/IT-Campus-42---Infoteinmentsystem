"""
weather_module.py
@K.Tschuertz

aufgabe des moduls: Wetterdaten von Open Meteo abrufen und in MetricPayload umwandeln
- logger wurde hinzugefügt
- wettericons können hochgeladen werden

todo:
- testen
- ordner erstellen und wettericons hochladen
"""

from datetime import datetime
import json
import logging
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from core.base_api_module import BaseAPIModule
from core.models import MetricPayload

logger = logging.getLogger(__name__)


class WeatherModule(BaseAPIModule):
    NUREMBERG_LAT = 49.4521
    NUREMBERG_LON = 11.0767
    TIMEZONE = "Europe/Berlin"

    WMO_LABELS = {
        0: "Klar",
        1: "Überwiegend klar",
        2: "Teilweise bewölkt",
        3: "Bewölkt",
        45: "Nebel",
        48: "Reifnebel",
        51: "Leichter Nieselregen",
        53: "Mäßiger Nieselregen",
        55: "Starker Nieselregen",
        61: "Leichter Regen",
        63: "Mäßiger Regen",
        65: "Starker Regen",
        71: "Leichter Schneefall",
        73: "Mäßiger Schneefall",
        75: "Starker Schneefall",
        80: "Leichte Regenschauer",
        81: "Mäßige Regenschauer",
        82: "Starke Regenschauer",
        95: "Gewitter",
    }

    WMO_ICON_GROUPS = {
        0: "sun",
        1: "sun",
        2: "cloud",
        3: "cloud",
        45: "cloud",
        48: "cloud",
        51: "rain",
        53: "rain",
        55: "rain",
        61: "rain",
        63: "rain",
        65: "rain",
        71: "snow",
        73: "snow",
        75: "snow",
        80: "rain",
        81: "rain",
        82: "rain",
        95: "rain",
    }

    ICON_DIR = Path(__file__).resolve().parent.parent / "assets" / "weather_icons"

    def __init__( #setzt startwerte und gibt sie an BaseAPIModule weiter
        self,
        module_name: str = "weather",
        display_title: str = "Wetter in Nürnberg",
        interval_sec: int = 1800,
    ):
        super().__init__(module_name, display_title, interval_sec)


    def _build_url(self) -> str: #erstellt die abfrage url für open meteo
        params = urllib.parse.urlencode(
            {
                "latitude": self.NUREMBERG_LAT,
                "longitude": self.NUREMBERG_LON,
                "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,precipitation,weather_code",
                "timezone": self.TIMEZONE,
            }
        )
        return f"https://api.open-meteo.com/v1/forecast?{params}"

    def _find_hour_index(self, times: list) -> int:
        if not times:
            logger.warning("Leere Zeitliste von Open-Meteo erhalten, nutze Index 0.")
            return 0
        now_berlin = datetime.now(ZoneInfo(self.TIMEZONE)).strftime("%Y-%m-%dT%H:00")
        for idx, ts in enumerate(times):
            if str(ts).startswith(now_berlin):
                return idx
        logger.debug("Aktuelle Stunde %s nicht in Zeitliste gefunden, nutze Index 0.", now_berlin)
        return 0

    def _get_at_index(self, series: list | None, idx: int):
        if not series or idx >= len(series):
            return None
        return series[idx]

    def _resolve_icon_url(self, code: int | None) -> str | None:
        """Mappt den Wettercode auf ein Icon und legt es über save_media() als current.png ab."""
        icon_group = self.WMO_ICON_GROUPS.get(code, "cloud") if code is not None else "cloud"
        icon_file = self.ICON_DIR / f"{icon_group}.png"

        if not icon_file.exists():
            logger.warning("Wetter-Icon '%s' unter '%s' nicht gefunden.", icon_group, icon_file)
            return None

        try:
            icon_bytes = icon_file.read_bytes()
            return self.save_media("current.png", icon_bytes)
        except OSError as exc:
            logger.warning("Wetter-Icon '%s' konnte nicht gespeichert werden: %s", icon_file, exc)
            return None

    def _fallback_payload(self, label: str = "Keine Daten") -> MetricPayload: #gibt ersatzwert bei fehler oder fehlenden wetterdaten aus
        return MetricPayload(
            value="—",
            label=label,
            sub_metrics={"Stadt": "Nürnberg"},
        )

    def fetch_data(self) -> MetricPayload: #holt wetterdaten und gibt metricpayload zurück
        url = self._build_url()
        try:
            with urllib.request.urlopen(url, timeout=10) as response:
                data = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            logger.warning("Open-Meteo Abruf fehlgeschlagen: %s", exc)
            return self._fallback_payload("Wetterdaten nicht verfügbar")

        hourly = data.get("hourly") or {}
        times = hourly.get("time") or []
        idx = self._find_hour_index(times)

        try:
            temp = self._get_at_index(hourly.get("temperature_2m"), idx)
            humidity = self._get_at_index(hourly.get("relative_humidity_2m"), idx)
            wind = self._get_at_index(hourly.get("wind_speed_10m"), idx)
            precip = self._get_at_index(hourly.get("precipitation"), idx)
            code = self._get_at_index(hourly.get("weather_code"), idx)

            if temp is None:
                logger.warning("Kein Temperaturwert für Index %s vorhanden.", idx)
                return self._fallback_payload("Keine Daten")

            parsed_code = int(code) if code is not None else None
            weather_label = (
                self.WMO_LABELS.get(parsed_code, "Wetter") if parsed_code is not None else "Wetter"
            )
            image_url = self._resolve_icon_url(parsed_code)

            sub_metrics: dict[str, str] = {"Stadt": "Nürnberg"}
            if humidity is not None:
                sub_metrics["Luftfeuchte"] = f"{round(float(humidity))} %"
            if wind is not None:
                sub_metrics["Wind"] = f"{round(float(wind), 1)} km/h"
            if precip is not None:
                sub_metrics["Niederschlag"] = f"{round(float(precip), 1)} mm"

            logger.debug("Wetterdaten für Nürnberg erfolgreich geladen (%s).", weather_label)
            return MetricPayload(
                value=f"{round(float(temp), 1)} °C",
                label=weather_label,
                sub_metrics=sub_metrics,
                image_url=image_url,
            )
        except (TypeError, ValueError) as exc:
            logger.warning("Ungültige Wetterdaten erhalten: %s", exc)
            return self._fallback_payload("Ungültige Wetterdaten")