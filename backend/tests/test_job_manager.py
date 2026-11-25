# test_job_manager.py
# @M.Volkmer

import logging
import time

from core.base_api_module import BaseAPIModule
from core.job_manager import JobManager
from core.models import ModulePayload
from modules.nina_module import BundeswarndienstModule
from modules.vgn_module import VGNModule

# Logging so konfigurieren, dass wir alle Status- und Fehlermeldungen des JobManagers im Terminal sehen
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


class KaputtesTestModul(BaseAPIModule):
    """Simuliert eine abgestürzte externe API, um die Fehler-Isolierung zu prüfen."""

    def fetch_data(self) -> ModulePayload:
        raise ConnectionError("Simulierter Netzwerkausfall bei Drittanbieter-API!")


def fake_db_upsert(module_name: str, display_title: str, payload_dict: dict) -> None:
    """
    Simuliert DBManager.upsert_module_data() von Person 1.
    Zeigt im Terminal an, welche Daten in PostgreSQL landen würden.
    """
    layout = payload_dict.get("layout")
    updated_at = payload_dict.get("updated_at")
    print(f"\n>>> [DB-SIMULATION] Speichere '{module_name}' ({display_title})")
    print(f"    Layout: {layout} | Zeitstempel: {updated_at}")

    if layout == "list":
        print(f"    Anzahl Einträge: {len(payload_dict.get('items', []))}")
    elif layout == "alert":
        print(
            f"    Aktive Warnungen: {len(payload_dict.get('alerts', []))} | "
            f"Kritisch (Overlay): {payload_dict.get('has_critical')}"
        )


if __name__ == "__main__":
    print("=== START: INTEGRATIONSTEST JOBMANAGER ===")

    # 1. JobManager mit unserer simulierten DB-Speicherfunktion erstellen
    manager = JobManager(on_data_fetched=fake_db_upsert)

    # 2. Echte Module + ein absichtlich kaputtes Modul registrieren
    manager.register_module(VGNModule(interval_sec=15))
    manager.register_module(BundeswarndienstModule(interval_sec=15))
    manager.register_module(
        KaputtesTestModul(
            module_name="BROKEN_TEST",
            display_title="Defekte Test-API",
            interval_sec=15,
        )
    )

    # 3. Scheduler starten (führt alle Module sofort 1x aus und plant danach das 15s-Intervall)
    manager.start(run_immediately=True)

    print("\nScheduler läuft jetzt im Hintergrund (wir warten 18 Sekunden für einen zweiten Zyklus)...\n")
    try:
        time.sleep(18)
    finally:
        manager.shutdown()
        print("\n=== ENDE: INTEGRATIONSTEST SAUBER BEENDET ===")