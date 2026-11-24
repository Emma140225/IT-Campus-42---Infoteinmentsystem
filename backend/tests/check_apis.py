from datetime import datetime
import requests


# 1. BBK NINA-API PRÜFEN (Nürnberg ARS: 095640000000)
#-----------------------------------------------------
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



# 2. VGN / VAG OPEN-DATA-API PRÜFEN
#-----------------------------------------------------
print("\n=== 2. VGN HALTESTELLEN- & ABFAHRTSTEST ===")
try:
    # Schritt A: Haltestelle suchen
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
            produkt = a.get("Produkt")

            # Soll- und Ist-Zeit aus der API holen
            soll_str = a.get("AbfahrtszeitSoll")
            ist_str = a.get("AbfahrtszeitIst")

            soll_dt = datetime.fromisoformat(soll_str)
            ist_dt = datetime.fromisoformat(ist_str)

            # Uhrzeit als HH:MM formatieren
            uhrzeit = ist_dt.strftime("%H:%M")

            # Verspätung in vollen Minuten berechnen
            verspaetung = round((ist_dt - soll_dt).total_seconds() / 60)
            verspaetung_info = f" (+{verspaetung})" if verspaetung > 0 else " (+0)"

            print(f"  -> [{produkt}] Linie {linie} -> {richtung} | Abfahrt: {uhrzeit}{verspaetung_info}")
    else:
        print(f"Keine Haltestelle für '{suchbegriff}' gefunden.")
except Exception as e:
    print(f"Fehler bei VGN-Abfrage: {e}")
            