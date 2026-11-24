'''
db_manager.py
@EPaulus
'''

import os
from typing import Any

class DBManager:
    '''
    Zentrale Datenbankschicht für das Backend.
    Verwaltet den psycopg-ConnectionPool und kapselt alle SQL_Aufrufe für den JobManager und die API-Module

    Noch nicht vollständig implementiert, nur ein Skelett
    '''

    def __init__(self, dsn: str | None=None, min_size: int = 1, max_size: int = 5) -> None:
        '''
        Initialisiert die Datenbank-Konfiguration und den Connection-Pool.
        Wenn "dsn" None ist, werden alle benötigten Daten (POSTGRES_HOST, POSTGRES_PORT,
        POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD) aus der .env geladen.
        '''
        self.dsn = dsn or self._build_dsn_from_env()
        self.min_size = min_size
        self.max_size = max_size
        self._pool: Any = None

    @staticmethod
    def build_dsn_from_env() -> str:
        '''
        Zusammensetzen des PostgreSQL-Connection-Strings aus der .env
        '''
        host = os.getenv("POSTGRES_HOST", "db")
        port = os.getenv("POSTGRES_PORT", "5432")
        dbname = os.getenv("POSTGRES_DB", "infoterminal")
        user = os.getenv("POSTGRES_USER", "terminal_admin")
        password = os.getenv("POSTGRES_PASSWORD", "")
        return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"
    
    def connect(self) -> None:
        '''
        Öffnet den Connection-Pool beim Start des Backend-Containers
        '''
        raise NotImplementedError("Wird in der nächsten Phase implementiert")

    def close(self) -> None:
        '''
        Schließt alle offenen Verbindungen beim Beenden des Containers
        '''
        raise NotImplementedError("Wird in der nächsten Phase implementiert")

    #region Speicheroperationen
    def save_module_data(self, module_name: str, display_title: str, payload: dict[str, Any]) -> int:
        '''
        Speichert neue Moduldaten über die SQL-Funktion 'upsert_module_data'
        Rotiert den Ringpuffer automatisch und löst den Notify-Trigger aus

        module_name: Eindeutiger technischer Modul-Key
        display_title: Anzeigename der Kachel im Monitor
        payload: JSONB-kompatibles Dictionary inklusive Pflichtfeld 'layout'
        return: Neue Ringpuffer-Slot
        '''
        raise NotImplementedError("Wird in der nächsten Phase implementiert")

    def set_module_active(self, module_name: str, is_active: bool) -> None:
        '''
        Aktiviert oder deaktiviert ein Modul aus der Tabelle 'modules'
        Löst das Event 'config_update' aus
        '''
        raise NotImplementedError("Wird in der nächsten Phase implementiert")
    #endregion

    #region Leseoperationen
    def get_active_module_config(self) -> list[dict[str, Any]]:
        '''
        Gibt alle aktiven Module aus 'modules' zurück, damit der Jobmanager seinen Abruf-Plan planen kann
        '''
        raise NotImplementedError("Wird in der nächsten Phase implementiert")
    
    def get_active_static_entries(self) -> list[dict[str, Any]]:
        '''
        Gibt alle aktuell gültigen und aktiven Einträge aus 'static_entries' zurück
        '''
        raise NotImplementedError("Wird in der nächsten Phase implementiert")
    #endregion
