# nina_module.py
# @M.Volkmer

import requests

from core.base_api_module import BaseAPIModule
from core.models import AlertItem, AlertPayload


class BundeswarndienstModule(BaseAPIModule):
    """
    Ruft aktive Bevölkerungsschutz- und Unwetterwarnungen (BBK NINA / DWD / MoWaS / Katwarn)
    für Nürnberg und die angrenzenden Gebiete ab, dedupliziert sie und setzt has_critical
    bei akuten Gefahrenlagen (Severe / Extreme).
    """

    DEFAULT_REGIONEN = {
        "095640000000": "Stadt Nürnberg",
        "095630000000": "Stadt Fürth",
        "095620000000": "Stadt Erlangen",
        "095650000000": "Stadt Schwabach",
        "095740000000": "Lkr. Nürnberger Land",
        "095730000000": "Lkr. Fürth",
        "095720000000": "Lkr. Erlangen-Höchstadt",
        "095760000000": "Lkr. Roth",
    }

    VALID_SEVERITIES = ("Minor", "Moderate", "Severe", "Extreme")       # Klassenattribute (nach PEP-8-Konventionen in Großbuchstaben) liegen einmalig auf der Klasse selbst, statt bei jedem Objekt neu im Speicher angelegt zu werden
    CRITICAL_SEVERITIES = ("Severe", "Extreme")                         # definiert die Schwelle, ab der das Frontend den normalen Kachelwechsel unterbrechen MUSS

    def __init__(
        self,
        module_name: str = "NINA",
        display_title: str = "Warnmeldungen Großraum Nürnberg",
        interval_sec: int = 60,
        regionen: dict[str, str] | None = None,
    ):
        super().__init__(               # warum super()? damit die __init__() der Elternklasse BaseAPIModule aufgerufen und nicht überschrieben wird
            module_name=module_name,
            display_title=display_title,
            interval_sec=interval_sec,
        )
        self.regionen = regionen or self.DEFAULT_REGIONEN
        self.base_url = "https://warnung.bund.de/api31"

    def _get_severity_icon(self, severity: str) -> str:
        """Erzeugt ein farblich passendes Warn-Piktogramm und speichert es über save_media()."""
        palette = {
            "Extreme": ("#b91c1c", "warning_extreme.svg"),   # Dunkelrot
            "Severe": ("#dc2626", "warning_severe.svg"),     # Rot
            "Moderate": ("#d97706", "warning_moderate.svg"), # Orange
            "Minor": ("#2563eb", "warning_minor.svg"),       # Blau
        }
        color, filename = palette.get(severity, ("#4b5563", "warning_info.svg"))

        svg_content = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
          <polygon points="32,6 60,56 4,56" fill="{color}" stroke="#ffffff" stroke-width="3" stroke-linejoin="round"/>
          <rect x="29" y="22" width="6" height="18" rx="3" fill="#ffffff"/>
          <circle cx="32" cy="47" r="3.5" fill="#ffffff"/>
        </svg>"""

        return self.save_media(filename, svg_content.encode("utf-8"))

    def _fetch_warning_description(self, warn_id: str) -> str:      # Das ist eine interne Hilfsmethode dieser Klasse, gekennzeichnet mit einem führenden Unterstrich
        """Lädt den ausführlichen Beschreibungstext zu einer einzelnen Warn-ID."""
        detail_url = f"{self.base_url}/warnings/{warn_id}.json"
        try:
            resp = requests.get(detail_url, timeout=10)
            if resp.ok:
                info_list = resp.json().get("info", [])
                if info_list:               # prüft, ob die Liste nicht leer ist (verhindert einen IndexError)
                    raw_desc = info_list[0].get("description", "")
                    # <br/> und <br> durch saubere Zeilenumbrüche ersetzen
                    clean_desc = raw_desc.replace("<br/>", "\n").replace("<br>", "\n")
                    return clean_desc.strip()       # entfernt führende und nachfolgende Leerzeichen und Zeilenumbrüche
        except Exception:
            pass
        return ""       # gibt einen leeren String zurück, wenn die Beschreibung nicht abgerufen werden konnte (damit nicht die komplette Kachel ausfällt)

    def fetch_data(self) -> AlertPayload:       # kein TRY/EXCEPT hier, weil der JobManager die Fehlerbehandlung übernimmt
        eindeutige_warnungen: dict[str, dict] = {}

        for ars, region_name in self.regionen.items():
            dashboard_url = f"{self.base_url}/dashboard/{ars}.json"
            response = requests.get(dashboard_url, timeout=10)
            response.raise_for_status()

            for w in response.json():
                warn_id = w.get("id")
                if not warn_id:
                    continue

                if warn_id not in eindeutige_warnungen:
                    raw_severity = w.get("severity", "Minor")
                    severity = raw_severity if raw_severity in self.VALID_SEVERITIES else "Minor" # Abfangen von evtl. zukünftig auftretender Änderungen im Bereich Status
                    title = w.get("i18nTitle", {}).get("de", "Unbekannte Warnmeldung")

                    eindeutige_warnungen[warn_id] = {
                        "id": warn_id,
                        "headline": title,
                        "severity": severity,
                        "regionen": [region_name],
                    }
                else:
                    if region_name not in eindeutige_warnungen[warn_id]["regionen"]:        # Verhindert, dass ein Regionsname doppelt in der Liste landet
                        eindeutige_warnungen[warn_id]["regionen"].append(region_name)

        alert_items: list[AlertItem] = []
        has_critical = False
        severity_rank = {"Extreme": 4, "Severe": 3, "Moderate": 2, "Minor": 1}
        highest_severity = "Minor"

        for warn_id, data in eindeutige_warnungen.items():
            description = self._fetch_warning_description(warn_id)  # erst in dieser Schleife abrufen, um unnötige Requests zu sparen
            area_text = ", ".join(data["regionen"])                 # macht aus einer Python-Liste einen lesbaren String

            if data["severity"] in self.CRITICAL_SEVERITIES:
                has_critical = True

            if severity_rank.get(data["severity"], 0) > severity_rank.get(highest_severity, 0):
                highest_severity = data["severity"]

            alert_items.append(
                AlertItem(
                    id=warn_id,
                    headline=data["headline"],
                    description=description,
                    severity=data["severity"],
                    area=area_text,
                    image_url=self._get_severity_icon(data["severity"]),
                )
            )

        return AlertPayload(
            has_critical=has_critical,
            alerts=alert_items,
            image_url=self._get_severity_icon(highest_severity),
        )


# Kleiner Direkt-Test beim Ausführen dieser Datei
if __name__ == "__main__":
    import json

    nina = BundeswarndienstModule()
    result_dict = nina.to_payload_dict()
    print(json.dumps(result_dict, indent=2, ensure_ascii=False))