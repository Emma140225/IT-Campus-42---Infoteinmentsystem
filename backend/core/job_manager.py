# job_manager.py
# @M.Volkmer

import logging
from typing import Callable, List                                       # Callable = Typannotation für Funktionen, z. B. Callable[[str, str, dict], None] bedeutet: eine Funktion, die drei Argumente (str, str, dict) annimmt und None zurückgibt
from apscheduler.schedulers.background import BackgroundScheduler       # BackgroundScheduler = Scheduler, der in einem eigenen Thread läuft und die Jobs im Hintergrund ausführt

from .base_api_module import BaseAPIModule

logger = logging.getLogger(__name__)    # Logging-Instanz für diese Datei, damit wir die Logmeldungen sauber mit Modulnamen versehen können (z. B. "job_manager.py: INFO: ...")


class JobManager:
    """
    Verwaltet alle registrierten API-Module, führt sie in ihrem jeweiligen
    Intervall (interval_sec) aus, isoliert Fehler pro Modul und übergibt
    die validierten JSONB-Payloads an die Speicher-Callback-Funktion (DBManager).
    """

    def __init__(self, on_data_fetched: Callable[[str, str, dict], None]): # Es wird eine Funktion erwartet, die drei Argumente annimmt (module_name: str, display_title: str, payload_dict: dict) und nichts (None) zurückgibt
                                                                           # JobManagerkennt weder PostgreSQL noch SQL-Befehle, er reicht das fertige Paket einfach an die übergebene Funktion weiter
        """                                                                
        :param on_data_fetched: Callback-Funktion mit Signatur (module_name, display_title, payload_dict),
                                z. B. DBManager.upsert_module_data
        """
        self.on_data_fetched = on_data_fetched
        self.scheduler = BackgroundScheduler()  # Hintergrund-Thread, sodass der Hauptthread des Containers nicht blockiert wird und sauber auf Stopp-Signale von Docker reagieren kann
        self.modules: List[BaseAPIModule] = []

    def register_module(self, module: BaseAPIModule) -> None:
        """Registriert ein API-Modul (entweder täglich zur festen Uhrzeit oder im Sekunden-Intervall)."""
        self.modules.append(module)

        if module.daily_time:
            hour_str, minute_str = module.daily_time.split(":")
            self.scheduler.add_job(
                func=self._execute_module,       # keinen runden Klammern, weil wir die Funktion selbst übergeben und nicht das Ergebnis eines Funktionsaufrufs
                trigger="cron",                  # Führt den Job täglich zur festgelegten Uhrzeit aus (statt eines Sekunden-Intervalls)
                hour=int(hour_str),              # Stunde aus dem String "HH:MM" als Ganzzahl
                minute=int(minute_str),          # Minute aus dem String "HH:MM" als Ganzzahl
                args=[module],                   # sagt dem Scheduler, welches Modul-Objekt er beim späteren Aufruf als Parameter hineinreichen soll
                id=f"job_{module.module_name}",  # Falls ein Modul neu registriert wird, ersetzt der Scheduler den alten Job sauber,
                replace_existing=True,           # statt zwei parallele Jobs für dasselbe Modul zu starten
            )
            logger.info(
                "Modul '%s' (%s) täglich um %s Uhr registriert.",
                module.module_name,
                module.display_title,
                module.daily_time,
            )
        else:
            self.scheduler.add_job(
                func=self._execute_module,       
                trigger="interval",              
                seconds=module.interval_sec,
                args=[module],                   
                id=f"job_{module.module_name}",  
                replace_existing=True,           
            )
            logger.info(
                "Modul '%s' (%s) mit Intervall %ss registriert.",
                module.module_name,
                module.display_title,
                module.interval_sec,
            )

    def _execute_module(self, module: BaseAPIModule) -> None: # 
        """
        Führt genau ein Modul isoliert aus. Schlägt die externe API fehl,
        wird der Fehler geloggt, ohne andere Module oder den Scheduler zu stoppen.
        """
        try:
            logger.info("Starte Datenabruf für Modul '%s'...", module.module_name)
            payload_dict = module.to_payload_dict()
            self.on_data_fetched(module.module_name, module.display_title, payload_dict)
            logger.info("Modul '%s' erfolgreich aktualisiert.", module.module_name)
        except Exception as exc:
            logger.error(
                "Fehler beim Abruf von Modul '%s': %s",
                module.module_name,
                exc,
                exc_info=True,
            )

    def run_all_once(self) -> None:
        """Führt alle registrierten Module sofort einmalig aus (z. B. direkt beim Container-Start)."""
        for module in self.modules:
            self._execute_module(module)

    def start(self, run_immediately: bool = True) -> None:
        """Startet den Hintergrund-Scheduler."""
        if run_immediately:
            self.run_all_once()
        self.scheduler.start()
        logger.info("JobManager Scheduler gestartet (%d aktive Jobs).", len(self.modules))

    def shutdown(self) -> None:
        """Stoppt den Hintergrund-Scheduler sauber."""
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("JobManager Scheduler gestoppt.")