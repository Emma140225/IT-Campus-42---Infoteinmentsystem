import html
import re
import xml.etree.ElementTree as ET
import requests

from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload


class BSIModule(BaseAPIModule):
    """Ruft die aktuellsten Sicherheitshinweise des BSI (CERT-Bund) per RSS-Feed ab."""

    def __init__(
        self,
        module_name: str = "BSI",
        display_title: str = "BSI Sicherheitshinweise",
        interval_sec: int = 1800,  # Alle 30 Minuten
        limit: int = 5,
    ):
        super().__init__(
            module_name=module_name,
            display_title=display_title,
            interval_sec=interval_sec,
        )
        self.limit = limit
        self.feed_url = "https://wid.cert-bund.de/content/public/securityAdvisory/rss"

    @staticmethod
    def _clean_description(raw_desc: str) -> str:
        """Entfernt HTML-Tags und überflüssige Zeilenumbrüche, behält aber den vollen Satz."""
        unescaped = html.unescape(raw_desc)
        no_tags = re.sub(r"<[^>]+>", " ", unescaped)
        return re.sub(r"\s+", " ", no_tags).strip()

    def _get_risk_icon(self, badge: str) -> str:
        """Erzeugt ein farblich passendes Risiko-Schild für die BSI-Einstufung."""
        palette = {
            "Kritisch": ("#b91c1c", "bsi_kritisch.svg"),
            "Hoch": ("#dc2626", "bsi_hoch.svg"),
            "Mittel": ("#d97706", "bsi_mittel.svg"),
            "Niedrig": ("#2563eb", "bsi_niedrig.svg"),
        }
        color, filename = palette.get(badge, ("#4b5563", "bsi_info.svg"))

        svg_content = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
          <path d="M32 6 L54 15 V31 C54 45 44 54 32 58 C20 54 10 45 10 31 V15 Z" fill="{color}" stroke="#ffffff" stroke-width="3"/>
          <rect x="29" y="20" width="6" height="17" rx="3" fill="#ffffff"/>
          <circle cx="32" cy="44" r="3.2" fill="#ffffff"/>
        </svg>"""

        return self.save_media(filename, svg_content.encode("utf-8"))

    def fetch_data(self) -> ListPayload:
        response = requests.get(self.feed_url, timeout=10)
        response.raise_for_status()

        root = ET.fromstring(response.content)
        raw_items = root.findall(".//item")[: self.limit]

        items: list[ListItem] = []
        for entry in raw_items:
            raw_title = entry.findtext("title", default="Ohne Titel")
            clean_title = html.unescape(raw_title).strip()

            # Risikostufe (z. B. [kritisch], [hoch], [mittel], [niedrig]) für das Badge auslesen
            badge = "BSI"
            for level in ("kritisch", "hoch", "mittel", "niedrig"):
                if f"[{level}]" in clean_title.lower():
                    badge = level.capitalize()
                    break

            # Präfixe wie "[UPDATE] [hoch] " aus dem Titel entfernen, damit er kompakter wirkt
            display_text = re.sub(r"^(\[[^\]]+\]\s*)+", "", clean_title).strip()

            # Beschreibung aus <description> auslesen
            raw_desc = entry.findtext("description", default="")
            summary = self._clean_description(raw_desc)

            pub_date = entry.findtext("pubDate", default="").strip()
            short_date = pub_date[:16] if pub_date else ""

            # Beschreibung bevorzugt anzeigen, Datum ergänzen
            if summary:
                secondary_text = f"{summary} ({short_date})" if short_date else summary
            else:
                secondary_text = f"CERT-Bund · {short_date}" if short_date else "CERT-Bund"

            items.append(
                ListItem(
                    primary=display_text,
                    secondary=secondary_text,
                    badge=badge,
                    image_url=self._get_risk_icon(badge),
                )
            )

        return ListPayload(items=items)


if __name__ == "__main__":
    import json

    bsi = BSIModule()
    print(json.dumps(bsi.to_payload_dict(), indent=2, ensure_ascii=False))