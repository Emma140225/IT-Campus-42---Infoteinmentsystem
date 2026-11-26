# main.py
# @M.Volkmer

import logging
import os
import signal
import threading
from typing import Callable

from core.job_manager import JobManager
from modules.nina_module import BundeswarndienstModule
from modules.vgn_module import VGNModule
from modules.joke_module import JokeModule
from modules.quote_module import QuoteModule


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

    # 3. Module registrieren (Person 3: VGN & NINA)
    manager.register_module(
        VGNModule(
            module_name="VGN",
            display_title="Abfahrten BFW Nürnberg",
            interval_sec=60,
            stop_id="1298",
            limit=5,
        )
    )
    manager.register_module(
        BundeswarndienstModule(
            module_name="NINA",
            display_title="Warnmeldungen Großraum Nürnberg",
            interval_sec=60,
        )
    )
    manager.register_module(
        JokeModule(
            module_name="WITZ",
            display_title="Witz des Tages",
            daily_time="06:00",
        )
    )
    manager.register_module(
        QuoteModule(
            module_name="ZITAT",
            display_title="Spruch des Tages",
            daily_time="06:00",
        )
    )

    # ------------------------------------------------------------------
    # PLATZHALTER FÜR PERSON 4 (Wetter & News Feeds):
    # Sobald WeatherModule / NewsModule auf dev liegen, hier einkommentieren:
    #
    # from modules.weather_module import WeatherModule
    # manager.register_module(WeatherModule(interval_sec=3600))
    # ------------------------------------------------------------------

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