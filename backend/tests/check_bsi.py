# check_bsi.py
# @M.Volkmer

import xml.etree.ElementTree as ET
import requests

feeds = {
    "CERT-Bund (Schwachstellen)": "https://wid.cert-bund.de/content/public/securityAdvisory/rss",
    "BSI News & Bürgerwarnungen": "https://www.bsi.bund.de/SiteGlobals/Functions/RSSFeed/RSSNewsfeed/RSSNewsfeed.xml",
}

for name, url in feeds.items():
    print(f"\n=== {name} ===")
    try:
        resp = requests.get(url, timeout=10)
        print(f"Status: {resp.status_code}")
        root = ET.fromstring(resp.content)
        items = root.findall(".//item")[:3]
        for item in items:
            title = item.findtext("title", default="").strip()
            pub_date = item.findtext("pubDate", default="").strip()
            print(f"- [{pub_date}] {title}")
    except Exception as exc:
        print(f"Fehler: {exc}")