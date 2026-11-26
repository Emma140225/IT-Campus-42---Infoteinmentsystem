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

            pub_date = entry.findtext("pubDate", default="").strip()
            short_date = pub_date[:16] if pub_date else "Aktuell"

            items.append(
                ListItem(
                    primary=display_text,
                    secondary=f"CERT-Bund · {short_date}",
                    badge=badge,
                )
            )

        return ListPayload(items=items)


if __name__ == "__main__":
    import json

    bsi = BSIModule()
    print(json.dumps(bsi.to_payload_dict(), indent=2, ensure_ascii=False))