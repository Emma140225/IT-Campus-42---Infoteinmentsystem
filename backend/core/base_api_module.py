# base_api_module.py
# @M.Volkmer

import os
from abc import ABC, abstractmethod     # ABC = Abstract Base Class (Abstrakte Basisklassen)
from pathlib import Path
import requests

from .models import ModulePayload


class BaseAPIModule(ABC):
    """
    Verbindlicher Schnittstellenvertrag für alle Datenmodule (Person 3 & Person 4).
    Jedes konkrete Modul erbt von dieser Klasse und implementiert fetch_data().
    """
    MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", "/app/media"))
    MEDIA_WEB_PREFIX = "/media"

    def __init__(self, module_name: str, display_title: str, interval_sec: int = 60, daily_time: str | None = None):
        if interval_sec < 10:
            raise ValueError("interval_sec muss mindestens 10 Sekunden betragen (DB-Constraint).")

        self.module_name = module_name        # Eindeutiger DB-Primärschlüssel, z. B. "VGN"
        self.display_title = display_title    # Anzeigename auf dem Flur-Monitor
        self.interval_sec = interval_sec      # Abrufintervall in Sekunden
        self.daily_time = daily_time          # Spezifische Uhrzeit für tägliche Aktualisierungen

    def save_media(self, filename: str, data: bytes) -> str:
        """
        Speichert Bild-Bytes atomar in /app/media/<module_name>/<filename>
        und gibt den NGINX-Web-Pfad /media/<module_name>/<filename> zurück.
        """
        safe_name = Path(filename).name  # Verhindert Path-Traversal (z. B. "../../etc/passwd")
        if not safe_name:
            raise ValueError("Ungültiger Dateiname für Medienspeicherung.")

        target_dir = self.MEDIA_ROOT / self.module_name
        target_dir.mkdir(parents=True, exist_ok=True)

        target_file = target_dir / safe_name
        tmp_file = target_dir / f".{safe_name}.tmp"

        # Atomares Schreiben: erst temporäre Datei füllen, dann umbenennen
        tmp_file.write_bytes(data)
        os.replace(tmp_file, target_file)
        try:
            os.chmod(target_file, 0o644)  # Leserechte für NGINX im Docker-Container sicherstellen
        except OSError:
            pass

        return f"{self.MEDIA_WEB_PREFIX}/{self.module_name}/{safe_name}"

    def download_and_save_media(self, url: str, filename: str, timeout: int = 10) -> str | None:
        """
        Lädt ein Bild herunter und speichert es über save_media().
        Gibt bei Netzwerkfehlern None zurück, damit das Modul nicht abstürzt.
        """
        try:
            response = requests.get(url, timeout=timeout)
            response.raise_for_status()
            return self.save_media(filename, response.content)
        except Exception:
            return None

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