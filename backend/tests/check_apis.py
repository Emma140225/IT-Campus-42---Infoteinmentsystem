# check_apis.py
# @M.Volkmer

from datetime import datetime
import requests


REGIONEN = {
    "095640000000": "Stadt Nürnberg",
    "095630000000": "Stadt Fürth",
    "095620000000": "Stadt Erlangen",
    "095650000000": "Stadt Schwabach",
    "095740000000": "Lkr. Nürnberger Land",
    "095730000000": "Lkr. Fürth",
    "095720000000": "Lkr. Erlangen-Höchstadt",
    "095760000000": "Lkr. Roth",
}

print("=== BBK NINA TEST: NÜRNBERG & UMGEBUNG ===")
eindeutige_warnungen = {}  # Key = warn_id (verhindert Duplikate)

for ars, region_name in REGIONEN.items():
    url = f"https://warnung.bund.de/api31/dashboard/{ars}.json"
    try:
        resp = requests.get(url, timeout=10)
        if not resp.ok:
            print(f"[Fehler] {region_name} ({ars}): HTTP {resp.status_code}")
            continue

        for w in resp.json():
            warn_id = w.get("id")
            if warn_id not in eindeutige_warnungen:
                eindeutige_warnungen[warn_id] = {
                    "id": warn_id,
                    "severity": w.get("severity"),
                    "title": w.get("i18nTitle", {}).get("de", "Kein Titel"),
                    "regionen": [region_name],
                }
            else:
                # Warnung existiert schon -> Region zur Liste hinzufügen
                eindeutige_warnungen[warn_id]["regionen"].append(region_name)
    except Exception as e:
        print(f"[Exception] {region_name}: {e}")

print(f"Aktive eindeutige Meldungen im Großraum: {len(eindeutige_warnungen)}")
for warn in eindeutige_warnungen.values():
    betroffene_gebiete = ", ".join(warn["regionen"])
    print(f"  -> [{warn['severity']}] {warn['title']} (Betrifft: {betroffene_gebiete})")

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
            