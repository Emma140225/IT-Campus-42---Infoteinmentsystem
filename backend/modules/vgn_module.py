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

    def _get_transport_icon(self, product: str) -> str:
        """Erzeugt ein VGN-Verkehrsmittel-Icon (U-Bahn, S-Bahn, Tram, Bus) und speichert es über save_media()."""
        prod_lower = product.lower()
        if "u-bahn" in prod_lower or prod_lower == "u":
            bg, label, filename = "#005aa0", "U", "icon_ubahn.svg"
        elif "s-bahn" in prod_lower or prod_lower == "s":
            bg, label, filename = "#008d36", "S", "icon_sbahn.svg"
        elif "tram" in prod_lower or "straßenbahn" in prod_lower:
            bg, label, filename = "#e30613", "T", "icon_tram.svg"
        else:
            bg, label, filename = "#951b81", "BUS", "icon_bus.svg"

        font_size = "22" if len(label) > 1 else "34"
        svg_content = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
          <rect x="4" y="4" width="56" height="56" rx="12" fill="{bg}"/>
          <text x="32" y="42" font-family="Arial, sans-serif" font-size="{font_size}" font-weight="bold" fill="#ffffff" text-anchor="middle">{label}</text>
        </svg>"""

        return self.save_media(filename, svg_content.encode("utf-8"))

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
                    image_url=self._get_transport_icon(produkt),
                )
            )

        return ListPayload(items=items)


# Kleiner Direkt-Test beim Ausführen dieser Datei
if __name__ == "__main__":
    import json

    vgn = VGNModule()
    result_dict = vgn.to_payload_dict()
    print(json.dumps(result_dict, indent=2, ensure_ascii=False))