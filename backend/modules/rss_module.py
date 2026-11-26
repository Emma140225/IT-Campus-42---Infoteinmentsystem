"""
rss_module.py
@K.Tschuertz

aufgabe:
sucht automatisch nach bild links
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
MEDIA_NS = "http://search.yahoo.com/mrss/"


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

    @staticmethod
    def _extract_image_url(element: ET.Element) -> str | None:
        """Sucht in einem Atom-Entry oder RSS-Item nach einer Bild-URL (<enclosure> / <media:content>)."""
        # 1. RSS <enclosure url="..." type="image/...">
        enclosure = element.find("enclosure")
        if enclosure is not None:
            url = enclosure.attrib.get("url", "").strip()
            media_type = enclosure.attrib.get("type", "").strip().lower()
            if url and (not media_type or media_type.startswith("image/")):
                return url

        # 2. Media-RSS <media:content url="..."> oder <media:thumbnail url="...">
        for tag in (f"{{{MEDIA_NS}}}content", f"{{{MEDIA_NS}}}thumbnail"):
            media_elem = element.find(tag)
            if media_elem is not None:
                url = media_elem.attrib.get("url", "").strip()
                media_type = media_elem.attrib.get("type", "").strip().lower()
                if url and (not media_type or media_type.startswith("image/")):
                    return url

        # 3. Atom <link rel="enclosure" type="image/..." href="...">
        for link in element.findall(f"{{{ATOM_NS}}}link"):
            if link.attrib.get("rel") == "enclosure":
                url = link.attrib.get("href", "").strip()
                media_type = link.attrib.get("type", "").strip().lower()
                if url and (not media_type or media_type.startswith("image/")):
                    return url

        return None

    def _download_item_image(self, img_url: str | None, index: int) -> str | None:
        """Lädt ein Vorschaubild herunter und speichert es unter festem Namen item_{index}.jpg."""
        if not img_url:
            return None
        try:
            return self.download_and_save_media(img_url, f"item_{index}.jpg")
        except Exception as exc:
            logger.debug("Vorschaubild '%s' für '%s' konnte nicht geladen werden: %s", img_url, self.module_name, exc)
            return None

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
                    img_url = self._extract_image_url(entry)
                    saved_image = self._download_item_image(img_url, len(items))
                    items.append(
                        ListItem(
                            primary=title,
                            secondary=summary,
                            badge=self.badge_label,
                            image_url=saved_image,
                        )
                    )
            return items

        # 2. RSS-Feed prüfen (z. B. Postillon)
        rss_items = root.findall("./channel/item")
        for item in rss_items[: self.max_items]:
            title = _strip_html_tags(item.findtext("title", default=""))
            description = _strip_html_tags(item.findtext("description", default=""))
            if title:
                img_url = self._extract_image_url(item)
                saved_image = self._download_item_image(img_url, len(items))
                items.append(
                    ListItem(
                        primary=title,
                        secondary=description,
                        badge=self.badge_label,
                        image_url=saved_image,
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
        feed_url: str = "https://feeds.feedburner.com/blogspot/rkEH",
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