# main.py
# @M.Volkmer

import logging
import os
import signal
import threading
from typing import Callable

from core.job_manager import JobManager
import modules
from core.module_loader import discover_modules


# Zentrales Logging-Format für Docker-Logs & Terminal
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("backend.main")


def create_storage_callback() -> tuple[Callable[[str, str, dict], None], object | None]:
    """
    Versucht, den DBManager (PostgreSQL) zu initialisieren.
    Falls die DB-Umgebungsvariablen fehlen oder DBManager noch im Aufbau ist,
    greift ein sicherer Konsolen-Fallback für lokale Tests.
    """
    db_host = os.getenv("POSTGRES_HOST")
    if db_host:
        try:
            from core.db_manager import DBManager  # Schnittstelle von Person 1

            db = DBManager()
            db.connect()  # Öffnet den ConnectionPool direkt beim Container-Start
            logger.info("PostgreSQL DBManager erfolgreich verbunden (Host: %s).", db_host)
            return db.save_module_data, db
        except Exception as exc:
            logger.warning(
                "DBManager konnte nicht initialisiert werden (%s). Nutze Konsolen-Fallback.",
                exc,
            )

    def console_fallback(module_name: str, display_title: str, payload_dict: dict) -> None:
        logger.info(
            "[DRY-RUN / OHNE DB] Modul '%s' (%s) -> Layout: '%s' | Updated: %s",
            module_name,
            display_title,
            payload_dict.get("layout"),
            payload_dict.get("updated_at"),
        )

    return console_fallback, None


def main() -> None:
    logger.info("=== Starte IT-Campus-42 Infotainment Backend ===")

    # 1. Speicher-Callback (PostgreSQL oder Fallback) vorbereiten
    on_data_fetched, db_instance = create_storage_callback()

    # 2. JobManager instanziieren
    manager = JobManager(on_data_fetched=on_data_fetched)

    # 3. Alle Module im Paket `modules/` automatisch erkennen und registrieren (OCP)
    for module in discover_modules(modules):
        manager.register_module(module)

    # 4. Graceful Shutdown für Docker (SIGTERM) & Strg+C (SIGINT) einrichten
    stop_event = threading.Event()

    def handle_shutdown_signal(signum, frame) -> None:
        sig_name = signal.Signals(signum).name
        logger.info("Stopp-Signal (%s) empfangen. Fahre Backend sauber herunter...", sig_name)
        stop_event.set()

    signal.signal(signal.SIGINT, handle_shutdown_signal)
    signal.signal(signal.SIGTERM, handle_shutdown_signal)

    # 5. Scheduler starten & Hauptthread schlafen legen, bis Stopp-Signal kommt
    manager.start(run_immediately=True)
    try:
        while not stop_event.is_set():
            stop_event.wait(timeout=1.0)
    finally:
        manager.shutdown()
        if db_instance and hasattr(db_instance, "close"):
            db_instance.close()
        logger.info("=== Backend sauber beendet ===")


if __name__ == "__main__":
    main()