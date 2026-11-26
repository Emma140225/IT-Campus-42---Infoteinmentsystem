"""
static_module.py
@K.Tschuertz

vorgesehene kategorien: allgemeine infos, events und fake news

todo:
- fake news implementieren
"""


from datetime import datetime, timezone
import logging

from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload

logger = logging.getLogger(__name__)


class StaticModule(BaseAPIModule):


    ALLOWED_CATEGORIES = {
        "allgemeine infos",
        "events",
    }

    def __init__(
        self,
        module_name: str = "static",
        display_title: str = "Hinweise",
        interval_sec: int = 60,
        entries: list[dict] | None = None,
    ):
        super().__init__(module_name, display_title, interval_sec)
        self.entries = entries or []

    @staticmethod
    def _parse_dt(value: datetime | str | None) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, datetime):
            dt = value
        elif isinstance(value, str):
            try:
                dt = datetime.fromisoformat(value)
            except ValueError as exc:
                logger.warning("Ungültiges Datumsformat '%s': %s", value, exc)
                return None
        else:
            logger.warning("Unerwarteter Datumstyp %s für Wert '%s'.", type(value).__name__, value)
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    def _is_valid(self, entry: dict, now: datetime) -> bool: #interne Prüfung innerhalb der Klasse
        
        category = str(entry.get("category", "")).strip().lower()
        if category not in self.ALLOWED_CATEGORIES:
            logger.debug("Eintrag mit Kategorie '%s' verworfen.", category)
            return False

        valid_from = self._parse_dt(entry.get("valid_from"))
        if valid_from is not None and now < valid_from:
            logger.debug("Eintrag '%s' ist noch nicht gültig (ab %s).", entry.get("title", ""), valid_from)
            return False

        valid_until = self._parse_dt(entry.get("valid_until"))
        if valid_until is not None and now > valid_until:
            logger.debug("Eintrag '%s' ist abgelaufen (bis %s).", entry.get("title", ""), valid_until)
            return False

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
        logger.debug("StaticModule lieferte %d gültige Einträge.", len(items))
        return ListPayload(items=items)