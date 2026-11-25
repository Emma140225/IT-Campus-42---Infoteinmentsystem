# vgn_module.py
# @M.Volkmer

from datetime import datetime
import requests

from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload


class VGNModule(BaseAPIModule):
    """
    Ruft Live-Abfahrtszeiten für eine definierte VGN-Haltestelle ab
    und bereitet sie als ListPayload für den Flur-Monitor auf.
    """

    def __init__(
        self,
        module_name: str = "VGN",
        display_title: str = "Abfahrten BFW Nürnberg",
        interval_sec: int = 60,
        stop_id: str = "1298",
        limit: int = 5,
    ):
        # Konstruktor der Elternklasse BaseAPIModule aufrufen
        super().__init__(
            module_name=module_name,
            display_title=display_title,
            interval_sec=interval_sec,
        )
        self.stop_id = stop_id
        self.limit = limit
        self.api_url = f"https://start.vag.de/dm/api/v1/abfahrten/VGN/{self.stop_id}"

    def fetch_data(self) -> ListPayload:
        response = requests.get(self.api_url, timeout=10)
        response.raise_for_status()

        data = response.json()
        abfahrten = data.get("Abfahrten", [])
        items: list[ListItem] = []

        for a in abfahrten[: self.limit]:
            linie = str(a.get("Linienname", "?"))
            richtung = a.get("Richtungstext", "Unbekanntes Ziel")
            produkt = a.get("Produkt", "")

            soll_str = a.get("AbfahrtszeitSoll")
            ist_str = a.get("AbfahrtszeitIst")

            if soll_str and ist_str:
                soll_dt = datetime.fromisoformat(soll_str)
                ist_dt = datetime.fromisoformat(ist_str)

                uhrzeit = ist_dt.strftime("%H:%M")
                verspaetung = round((ist_dt - soll_dt).total_seconds() / 60)
                verspaetung_info = f" (+{verspaetung})" if verspaetung > 0 else " (+0)"
                zeit_anzeige = f"Abfahrt: {uhrzeit}{verspaetung_info}"
            else:
                zeit_anzeige = "Keine Zeitangabe"

            items.append(
                ListItem(
                    primary=f"[{produkt}] Linie {linie} -> {richtung}",
                    secondary=zeit_anzeige,
                    badge=linie,
                )
            )

        return ListPayload(items=items)


# Kleiner Direkt-Test beim Ausführen dieser Datei
if __name__ == "__main__":
    import json

    vgn = VGNModule()
    result_dict = vgn.to_payload_dict()
    print(json.dumps(result_dict, indent=2, ensure_ascii=False))