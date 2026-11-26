"""
rss_module.py
@K.Tschuertz
"""


from core.base_api_module import BaseAPIModule
from core.models import ListItem, ListPayload


class RssModule(BaseAPIModule):
    def __init__(
        self,
        module_name: str = "it-news",
        display_title: str = "Heise IT-News",
        interval_sec: int = 600,
        feed_url: str = "https://www.heise.de/thema/IT.xml", #json? mit xml möglich? :(
    ):
        super().__init__(module_name, display_title, interval_sec)
        self.feed_url = feed_url


    def fetch_data(self) -> ListPayload:
        #todo xml feed von self.feed_url laden und parsen
        items: list[ListItem] = []
        return ListPayload(items=items)