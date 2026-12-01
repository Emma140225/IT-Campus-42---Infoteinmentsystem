"""
rss_module.py
@K.Tschuertz

aufgabe:
news-einträge ohne bilder laden
"""

from html import unescape
import logging
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload

logger = logging.getLogger(__name__)

ATOM_NS = "http://www.w3.org/2005/Atom"


def _strip_html_tags(raw_html: str) -> str:
    """Entfernt HTML-Tags, decodiert HTML-Entities und normalisiert Leerzeichen."""
    if not raw_html:
        return ""
    clean_text = re.sub(r"<[^>]+>", " ", raw_html)
    clean_text = unescape(clean_text)
    return re.sub(r"\s+", " ", clean_text).strip()


class RssModule(BaseAPIModule):
    def __init__(
        self,
        module_name: str = "it-news",
        display_title: str = "Heise IT-News",
        interval_sec: int = 600,
        feed_url: str = "https://www.heise.de/rss/heise-atom.xml", #json? mit xml möglich? :( -> Ja, direkt als XML (Atom/RSS) parsen!
        badge_label: str = "Heise",
        max_items: int = 10,
    ):
        super().__init__(module_name, display_title, interval_sec)
        self.feed_url = feed_url
        self.badge_label = badge_label
        self.max_items = max_items

    def _fetch_xml(self, timeout_seconds: int = 15) -> str:
        """Lädt den XML-Inhalt eines Atom- oder RSS-Feeds über HTTP."""
        headers = {
            "User-Agent": "MonitorInfoSystemRssClient/1.0",
            "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml",
        }
        request = urllib.request.Request(url=self.feed_url, headers=headers, method="GET")
        with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset, errors="replace")

    def _parse_items(self, xml_content: str) -> list[ListItem]:
        """Parst sowohl Atom-Feeds (<entry>) als auch RSS-Feeds (<item>) in ListItem-Objekte."""
        root = ET.fromstring(xml_content)
        items: list[ListItem] = []

        # 1. Atom-Feed prüfen (z. B. heise)
        atom_entries = root.findall(f"{{{ATOM_NS}}}entry")
        if atom_entries:
            for entry in atom_entries[: self.max_items]:
                title = _strip_html_tags(entry.findtext(f"{{{ATOM_NS}}}title", default=""))
                summary = _strip_html_tags(entry.findtext(f"{{{ATOM_NS}}}summary", default=""))
                if not summary:
                    summary = _strip_html_tags(entry.findtext(f"{{{ATOM_NS}}}content", default=""))
                if title:
                    items.append(
                        ListItem(
                            primary=title,
                            secondary=summary,
                            badge=self.badge_label,
                            image_url=None,
                        )
                    )
            return items

        # 2. RSS-Feed prüfen (z. B. Postillon)
        rss_items = root.findall("./channel/item")
        for item in rss_items[: self.max_items]:
            title = _strip_html_tags(item.findtext("title", default=""))
            description = _strip_html_tags(item.findtext("description", default=""))
            if title:
                items.append(
                    ListItem(
                        primary=title,
                        secondary=description,
                        badge=self.badge_label,
                        image_url=None,
                    )
                )

        return items

    def fetch_data(self) -> ListPayload:
        # liest xml direkt ins ListPayload ein, den rest macht BaseAPIModule automatisch, (kein extra json nötig?)
        
        try:
            xml_content = self._fetch_xml()
            items = self._parse_items(xml_content)
            logger.debug(
                "Modul '%s' (%s) hat %d Einträge geladen.",
                self.module_name,
                self.feed_url,
                len(items),
            )
            return ListPayload(items=items)
        except (
            urllib.error.URLError,
            TimeoutError,
            ET.ParseError,
            UnicodeDecodeError,
        ) as exc:
            logger.warning("RSS/XML-Abruf für '%s' fehlgeschlagen: %s", self.module_name, exc)
            return ListPayload(
                items=[
                    ListItem(
                        primary="Feed aktuell nicht verfügbar",
                        secondary=self.display_title,
                        badge=self.badge_label,
                    )
                ]
            )


class PostillonRssModule(RssModule):
    """Eigenes Modul für den Postillon-RSS-Feed, damit module_loader.py es automatisch findet."""

    def __init__(
        self,
        module_name: str = "postillon",
        display_title: str = "Der Postillon",
        interval_sec: int = 600,
        feed_url: str = "https://www.der-postillon.com/feeds/posts/default?alt=rss",
        badge_label: str = "Postillon",
        max_items: int = 10,
    ):
        super().__init__(
            module_name=module_name,
            display_title=display_title,
            interval_sec=interval_sec,
            feed_url=feed_url,
            badge_label=badge_label,
            max_items=max_items,
        )