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

    VALID_SEVERITIES = ("Minor", "Moderate", "Severe", "Extreme")
    CRITICAL_SEVERITIES = ("Severe", "Extreme")

    def __init__(
        self,
        module_name: str = "NINA",
        display_title: str = "Warnmeldungen Großraum Nürnberg",
        interval_sec: int = 60,
        regionen: dict[str, str] | None = None,
    ):
        super().__init__(
            module_name=module_name,
            display_title=display_title,
            interval_sec=interval_sec,
        )
        self.regionen = regionen or self.DEFAULT_REGIONEN
        self.base_url = "https://warnung.bund.de/api31"

    def _fetch_warning_description(self, warn_id: str) -> str:
        """Lädt den ausführlichen Beschreibungstext zu einer einzelnen Warn-ID."""
        detail_url = f"{self.base_url}/warnings/{warn_id}.json"
        try:
            resp = requests.get(detail_url, timeout=10)
            if resp.ok:
                info_list = resp.json().get("info", [])
                if info_list:
                    raw_desc = info_list[0].get("description", "")
                    # <br/> und <br> durch saubere Zeilenumbrüche ersetzen
                    clean_desc = raw_desc.replace("<br/>", "\n").replace("<br>", "\n")
                    return clean_desc.strip()
        except Exception:
            pass
        return ""

    def fetch_data(self) -> AlertPayload:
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
                    severity = raw_severity if raw_severity in self.VALID_SEVERITIES else "Minor"
                    title = w.get("i18nTitle", {}).get("de", "Unbekannte Warnmeldung")

                    eindeutige_warnungen[warn_id] = {
                        "id": warn_id,
                        "headline": title,
                        "severity": severity,
                        "regionen": [region_name],
                    }
                else:
                    if region_name not in eindeutige_warnungen[warn_id]["regionen"]:
                        eindeutige_warnungen[warn_id]["regionen"].append(region_name)

        alert_items: list[AlertItem] = []
        has_critical = False

        for warn_id, data in eindeutige_warnungen.items():
            description = self._fetch_warning_description(warn_id)
            area_text = ", ".join(data["regionen"])

            if data["severity"] in self.CRITICAL_SEVERITIES:
                has_critical = True

            alert_items.append(
                AlertItem(
                    id=warn_id,
                    headline=data["headline"],
                    description=description,
                    severity=data["severity"],
                    area=area_text,
                )
            )

        return AlertPayload(
            has_critical=has_critical,
            alerts=alert_items,
        )


if __name__ == "__main__":
    import json

    nina = BundeswarndienstModule()
    result_dict = nina.to_payload_dict()
    print(json.dumps(result_dict, indent=2, ensure_ascii=False))