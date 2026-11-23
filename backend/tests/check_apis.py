import requests

# ==========================================
# 1. BBK NINA-API PRÜFEN (Nürnberg ARS: 095640000000)
# ==========================================
ARS_NUERNBERG = "095640000000"
nina_url = f"https://warnung.bund.de/api31/dashboard/{ARS_NUERNBERG}.json"

print("=== 1. BBK NINA DASHBOARD TEST ===")
try:
    resp_nina = requests.get(nina_url, timeout=10)
    print(f"HTTP-Status: {resp_nina.status_code}")
    warnings = resp_nina.json()
    print(f"Anzahl aktiver Meldungen: {len(warnings)}")

    for w in warnings:
        warn_id = w.get("id")
        severity = w.get("severity")  # CAP-Stufen: Minor, Moderate, Severe, Extreme
        title = w.get("i18nTitle", {}).get("de", "Kein Titel")
        print(f"  -> ID: {warn_id} | Severity: {severity} | Titel: {title}")

        # Detail-Endpunkt für die Meldung testen
        detail_url = f"https://warnung.bund.de/api31/warnings/{warn_id}.json"
        detail_resp = requests.get(detail_url, timeout=10)
        if detail_resp.ok:
            info = detail_resp.json().get("info", [{}])[0]
            print(f"     Headline: {info.get('headline')}")
            print(f"     Description (gekürzt): {str(info.get('description', ''))[:100]}...")
except Exception as e:
    print(f"Fehler bei NINA-Abfrage: {e}")


# ==========================================
# 2. VGN / VAG OPEN-DATA-API PRÜFEN
# ==========================================
print("\n=== 2. VGN HALTESTELLEN- & ABFAHRTSTEST ===")
try:
    # Schritt A: Haltestelle suchen (z. B. "Frankenstraße" für BFW Nürnberg)
    suchbegriff = "Berufsförderungswerk"
    stop_url = f"https://start.vag.de/dm/api/v1/haltestellen/VGN?name={suchbegriff}"
    resp_stops = requests.get(stop_url, timeout=10)
    stops = resp_stops.json().get("Haltestellen", [])

    if stops:
        erste_haltestelle = stops[0]
        vgn_kennung = erste_haltestelle.get("VGNKennung")
        haltestellen_name = erste_haltestelle.get("Haltestellenname")
        print(f"Gefundene Haltestelle: {haltestellen_name} (Kennung: {vgn_kennung})")

        # Schritt B: Aktuelle Abfahrten abrufen
        dep_url = f"https://start.vag.de/dm/api/v1/abfahrten/VGN/{vgn_kennung}"
        resp_dep = requests.get(dep_url, timeout=10)
        abfahrten = resp_dep.json().get("Abfahrten", [])

        print(f"Nächste {min(5, len(abfahrten))} Abfahrten:")
        for a in abfahrten[:5]:
            linie = a.get("Linienname")
            richtung = a.get("Richtungstext")
            ist_zeit = a.get("AbfahrtszeitIst")
            produkt = a.get("Produkt")
            print(f"  -> [{produkt}] Linie {linie} -> {richtung} | Abfahrt: {ist_zeit}")
    else:
        print(f"Keine Haltestelle für '{suchbegriff}' gefunden.")
except Exception as e:
    print(f"Fehler bei VGN-Abfrage: {e}")