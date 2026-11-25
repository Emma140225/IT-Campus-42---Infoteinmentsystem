# job_manager.py
# @M.Volkmer

import logging
from typing import Callable, List
from apscheduler.schedulers.background import BackgroundScheduler

from .base_api_module import BaseAPIModule

logger = logging.getLogger(__name__)


class JobManager:
    """
    Verwaltet alle registrierten API-Module, führt sie in ihrem jeweiligen
    Intervall (interval_sec) aus, isoliert Fehler pro Modul und übergibt
    die validierten JSONB-Payloads an die Speicher-Callback-Funktion (DBManager).
    """

    def __init__(self, on_data_fetched: Callable[[str, str, dict], None]):
        """
        :param on_data_fetched: Callback-Funktion mit Signatur (module_name, display_title, payload_dict),
                                z. B. DBManager.upsert_module_data
        """
        self.on_data_fetched = on_data_fetched
        self.scheduler = BackgroundScheduler()
        self.modules: List[BaseAPIModule] = []

    def register_module(self, module: BaseAPIModule) -> None:
        """Registriert ein API-Modul und plant dessen periodischen Abruf ein."""
        self.modules.append(module)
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

    def _execute_module(self, module: BaseAPIModule) -> None:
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