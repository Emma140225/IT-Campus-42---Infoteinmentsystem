"""
weather_module.py
@K.Tschuertz

aufgabe des moduls: Wetterdaten von Open Meteo abrufen und in MetricPayload umwandeln
logger wurde hinzugefügt

todo:
- testen
"""

from datetime import datetime
import json
import logging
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

            weather_label = (
                self.WMO_LABELS.get(int(code), "Wetter") if code is not None else "Wetter"
            )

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
            )
        except (TypeError, ValueError) as exc:
            logger.warning("Ungültige Wetterdaten erhalten: %s", exc)
            return self._fallback_payload("Ungültige Wetterdaten")