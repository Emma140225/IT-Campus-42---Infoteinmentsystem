"""
static_module.py
@K.Tschuertz

vorgesehene kategorien: allgemeine infos, events und fake news
json liegt unter /data

"""


from datetime import datetime, timezone
import json
import logging
from pathlib import Path

from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload

logger = logging.getLogger(__name__)

FAKE_NEWS_PATH = Path(__file__).resolve().parent.parent / "data" / "fake_news.json"


class StaticModule(BaseAPIModule):


    ALLOWED_CATEGORIES = {
        "allgemeine infos",
        "events",
        "fake news",
    }

    def __init__(
        self,
        module_name: str = "static",
        display_title: str = "Hinweise",
        interval_sec: int = 60,
        entries: list[dict] | None = None,
    ):
        super().__init__(module_name, display_title, interval_sec)
        self.entries = entries if entries is not None else self._load_fake_news()

    @staticmethod
    def _load_fake_news() -> list[dict]:
        """Lädt Fake-News-Einträge aus backend/data/fake_news.json."""
        if not FAKE_NEWS_PATH.exists():
            logger.debug("Keine fake_news.json unter '%s' gefunden.", FAKE_NEWS_PATH)
            return []
        try:
            raw = json.loads(FAKE_NEWS_PATH.read_text(encoding="utf-8"))
            items = raw.get("items", raw) if isinstance(raw, dict) else raw
            if not isinstance(items, list):
                logger.warning("Ungültiges Format in '%s'.", FAKE_NEWS_PATH)
                return []
            return [
                {
                    **item,
                    "title": item.get("title") or item.get("schlagzeile", ""),
                    "text": item.get("text", ""),
                    "category": "fake news",
                }
                for item in items
                if isinstance(item, dict)
            ]
        except (OSError, json.JSONDecodeError) as exc:
            logger.warning("Konnte '%s' nicht laden: %s", FAKE_NEWS_PATH, exc)
            return []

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
                image_url=entry.get("image_url"),
            )
            for entry in self.entries
            if self._is_valid(entry, now)
        ]
        logger.debug("StaticModule lieferte %d gültige Einträge.", len(items))
        return ListPayload(items=items)