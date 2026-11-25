# base_api_module.py
# @M.Volkmer

from abc import ABC, abstractmethod     # ABC = Abstract Base Class (Abstrakte Basisklassen)
from .models import ModulePayload


class BaseAPIModule(ABC):
    """
    Verbindlicher Schnittstellenvertrag für alle Datenmodule (Person 3 & Person 4).
    Jedes konkrete Modul erbt von dieser Klasse und implementiert fetch_data().
    """

    def __init__(self, module_name: str, display_title: str, interval_sec: int = 60, daily_time: str | None = None):
        if interval_sec < 10:
            raise ValueError("interval_sec muss mindestens 10 Sekunden betragen (DB-Constraint).")

        self.module_name = module_name        # Eindeutiger DB-Primärschlüssel, z. B. "VGN"
        self.display_title = display_title    # Anzeigename auf dem Flur-Monitor
        self.interval_sec = interval_sec      # Abrufintervall in Sekunden
        self.daily_time = daily_time          # Spezifische Uhrzeit für tägliche Aktualisierungen

    @abstractmethod
    def fetch_data(self) -> ModulePayload:
        """
        Ruft die externe Schnittstelle ab, bereinigt die Rohdaten und gibt ein
        typsicheres Pydantic-Modell (ListPayload, AlertPayload, MetricPayload oder
        KeyValuePayload) zurück.
        """
        pass        # eigentliche Logik erst in den konkreten Unterklassen

    def to_payload_dict(self) -> dict:
        """
        Führt fetch_data() aus und wandelt das typisierte Modell in ein sauberes,
        JSONB-kompatibles Dictionary für DBManager.upsert_module_data() um.
        """
        payload = self.fetch_data()
        return payload.model_dump(mode="json")