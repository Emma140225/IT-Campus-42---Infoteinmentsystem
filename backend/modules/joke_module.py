# joke_module.py
# @M.Volkmer

import html
import requests

from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload


class JokeModule(BaseAPIModule):
    """Ruft den Witz des Tages über die WitzAPI ab und bereinigt HTML/Zeilenumbrüche."""

    def __init__(
        self,
        module_name: str = "WITZ",
        display_title: str = "Witz des Tages",
        daily_time: str = "06:00",
    ):
        super().__init__(
            module_name=module_name,
            display_title=display_title,
            daily_time=daily_time,
        )
        self.api_url = "https://witzapi.de/api/joke"

    def fetch_data(self) -> ListPayload:
        response = requests.get(self.api_url, params={"language": "de"}, timeout=10)
        response.raise_for_status()
        data = response.json()

        # WitzAPI gibt eine Liste mit einem Dict zurück: [{"text": "...", "language": "de"}]
        joke_obj = data[0] if isinstance(data, list) and data else data
        raw_text = joke_obj.get("text", "Heute leider kein Witz verfügbar.")

        # HTML-Entities (&quot; etc.) und <br>-Tags sauber bereinigen
        clean_text = html.unescape(raw_text)
        clean_text = clean_text.replace("<br/>", "\n").replace("<br>", "\n").strip()

        return ListPayload(
            items=[
                ListItem(
                    primary=clean_text,
                    secondary="Witz des Tages",
                    badge="Witz",
                )
            ]
        )


if __name__ == "__main__":
    import json

    joke = JokeModule()
    print(json.dumps(joke.to_payload_dict(), indent=2, ensure_ascii=False))
