"""
static_module.py
@K.Tschuertz
"""


from datetime import datetime, timezone

from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload

class StaticModule(BaseAPIModule):
    """todo: auf kategorien einigen und einfügen: 
    
    z.B, allgemeine infos wie besucher, events, warnungen, speiseplan, geburstage,prüfungstermine etc. 
    """
    def __init__(
        self,
        module_name: str = "static",
        display_title: str = "Hinweise",
        interval_sec: int = 60,
        entries: list[dict] | None = None,
    ):
        super().__init__(module_name, display_title, interval_sec)
        self.entries = entries or []


    def _is_valid(self, entry: dict, now: datetime) -> bool: #interne Prüfung innerhalb der Klasse
        #todo Kategorien sowie valid_from und valid_until prüfen
        return True

    def fetch_data(self) -> ListPayload:
        now = datetime.now(timezone.utc)
        items = [
            ListItem(
                primary=entry.get("title", ""),
                secondary=entry.get("text", ""),
                badge=entry.get("category", ""),
            )
            for entry in self.entries
            if self._is_valid(entry, now)
        ]
        return ListPayload(items=items)

