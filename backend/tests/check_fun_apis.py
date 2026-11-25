# check_fun_apis.py
# @M.Volkmer

import requests

print("=== 1. WITZ-API TEST ===")
try:
    # Offizieller WitzAPI-Endpunkt (liefert zufälligen deutschen Witz)
    resp_joke = requests.get("https://witzapi.de/api/joke", timeout=10)
    print(f"Status: {resp_joke.status_code}")
    print("Antwort:", resp_joke.json())
except Exception as e:
    print(f"Fehler WitzAPI: {e}")

print("\n=== 2. ZITAT-SERVICE.DE TEST ===")
try:
    # Offizieller Zitat-Service Endpunkt (Deutsch)
    resp_quote = requests.get(
        "https://api.zitat-service.de/v1/quote",
        params={"language": "de"},
        timeout=10,
    )
    print(f"Status: {resp_quote.status_code}")
    print("Antwort:", resp_quote.json())
except Exception as e:
    print(f"Fehler Zitat-Service: {e}")