# quote_module.py
# @M.Volkmer

import html
import requests

from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload


class QuoteModule(BaseAPIModule):
    """Ruft ein tägliches Zitat über die Zitat-Service.de API ab."""

    def __init__(
        self,
        module_name: str = "ZITAT",
        display_title: str = "Spruch des Tages",
        daily_time: str = "06:00",
    ):
        super().__init__(
            module_name=module_name,
            display_title=display_title,
            daily_time=daily_time,
        )
        self.api_url = "https://api.zitat-service.de/v1/quote"

    def fetch_data(self) -> ListPayload:
        response = requests.get(self.api_url, params={"language": "de"}, timeout=10)
        response.raise_for_status()
        data = response.json()

        raw_quote = data.get("quote", "Kein Zitat verfügbar.")
        clean_quote = html.unescape(raw_quote).strip()
        author = html.unescape(data.get("authorName", "Unbekannt")).strip()

        return ListPayload(
            items=[
                ListItem(
                    primary=f"„{clean_quote}“",
                    secondary=f"— {author}",
                    badge="Zitat",
                )
            ]
        )


if __name__ == "__main__":
    import json

    quote = QuoteModule()
    print(json.dumps(quote.to_payload_dict(), indent=2, ensure_ascii=False))