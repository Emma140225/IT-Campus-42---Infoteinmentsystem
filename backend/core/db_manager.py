'''
db_manager.py
@EPaulus
'''

import json
import logging      # Stellt einen Logger bereit der alle Logeinträge in den Dockerlogs speichert
import os
from typing import Any

import psycopg      # PostgreSQL-Treiber für Python
from psycopg.rows import dict_row   # Sorgt für die Rückgabe von automatischen Dictionarys statt Tupeln
from psycopg_pool import ConnectionPool # Verwaltet den Pool offener Datenbankverbindungen, parallel API-Jobs müssen dadurch keine neuen Verbindungen aufbauen

logger = logging.getLogger(__name__)

class DBManager:
    '''
    Zentrale Datenbankschicht für das Backend.
    Verwaltet den psycopg-ConnectionPool und kapselt alle SQL_Aufrufe für den JobManager und die API-Module

    Noch nicht vollständig implementiert, nur ein Skelett
    '''

    def __init__(self, dsn: str | None=None, min_size: int = 1, max_size: int = 5) -> None: # Speichert die Pool-Größe, min_size = 1 Verbindung bleibt dauerhaft offen mit Max_size=5 Verbindungen gleichzeitig
        '''
        Initialisiert die Datenbank-Konfiguration und den Connection-Pool.
        Wenn "dsn" None ist, werden alle benötigten Daten aus der .env geladen.
        '''
        self.dsn = dsn or self._build_dsn_from_env()
        self.min_size = min_size
        self.max_size = max_size
        self._pool: ConnectionPool | None=None

    @staticmethod
    def _build_dsn_from_env() -> str:
        '''
        Zusammensetzen des PostgreSQL-Connection-Strings aus der .env. Nutzt primär DB_BACKEND_USER und nutzt nur im Notfall POSTGRES_USER
        '''
        host = os.getenv("POSTGRES_HOST", "db")
        port = os.getenv("POSTGRES_PORT", "5432")
        dbname = os.getenv("POSTGRES_DB", "infoterminal")
        user = os.getenv("DB_BACKEND_USER") or os.getenv("POSTGRES_USER", "terminal_admin")
        password = os.getenv("DB_BACKEND_PASSWORD") or  os.getenv("POSTGRES_PASSWORD", "")
        return f"postgresql://{user}:{password}@{host}:{port}/{dbname}"
    
    def connect(self) -> None:
        '''
        Öffnet den Connection-Pool beim Start des Backend-Containers
        '''
        if self._pool is not None:
            return

        self._pool = ConnectionPool(        # Erstellt den Verbindungspool
            conninfo = self.dsn,
            min_size = self.min_size,
            max_size = self.max_size,
            timeout = 10.0,                 # Abbruch nach 10 Sekunden wenn die DB nicht ereihcbar ist
            open = True,                    # Minimale Verbindungsanzehl wird sofort geöffnet
            kwargs={"row_factory": dict_row}# Jede Verbindung liefert Ergebnisse als Dictionary zurück
        )
        logger.info(f"PostgreSQL ConnectionPool erfolgreich geöffnet (min={self.min_size}, max={self.max_size})")

    def close(self) -> None:
        '''
        Schließt alle offenen Verbindungen beim Beenden des Containers
        '''
        if self._pool is not None:
            self._pool.close()
            self._pool = None
            logger.info("PostgreSQL ConnectionPool sauber geschlossen.")
    
    def _ensure_pool(self) -> ConnectionPool:
        '''
        Stellt sicher, dass der Pool initialisiert ist, bevor eine Query läuft.
        Wenn save_module_data() aufgerufen wird ohne das vorher db.connect() gestartet wird, wird automatsch ein Pool erstellt
        '''
        if self._pool is None:
            self.connect()
        assert self._pool is not None
        return self._pool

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
        if "layout" not in payload:     # Verhindert das ein Modul, das kein gültiges Kachellayout hat, in die DB geschrieben wird
            raise ValueError(f"Payload für Modul '{module_name}' fehlt das Pflichtfeld 'layout'")

        pool = self._ensure_pool()
        payload_json = json.dumps(payload, ensure_ascii=False) # json.dumps() wandelt in sauberes JSON um, ensure_ascii=False sorgt dafür das Umlaute sauber gespeichert werden

        try:
            with pool.connection() as conn:     # Nimmt sich eine freie Verbidnung aus dem Pool und gibt sie am Ende wieder frei
                with conn.cursor() as cur:      
                    cur.execute("SELECT upsert_module_data(%s, %s, %s::jsonb) AS slot;",(module_name, display_title, payload_json)) # Nutzen von parametriesierten Platzhaltern um SQL-Injection zu vermeiden
                    row = cur.fetchone()                                                                                            # Ruft atomare SQL-Funktion auf die schreibt und NOTIFY terminal_update auslöst
                    slot = int(row["slot"]) if row else 0
                conn.commit()       # Schließt die Transaktion ab und speichert Daten dauerhaft in der DB
            logger.debug(f"Modul '{module_name}' erfolgreich in Slot {slot} gespeichert.")
            return slot
        except psycopg.OperationalError as exc:     # Fängt Verbindungsabbrüche sauber ab und reicht die Exception kontrolliert weiter
            logger.error(f"DB-Verbindungsfehler beim Speichern von '{module_name}': '{exc}'")
            raise

    def set_module_active(self, module_name: str, is_active: bool) -> None:
        '''
        Aktiviert oder deaktiviert ein Modul aus der Tabelle 'modules'
        Löst das Event 'config_update' aus
        '''
        pool = self._ensure_pool()
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("UPDATE modules\
                        SET is_active = %s, updated_at = NOW()\
                        WHERE module_name = %s;",(is_active, module_name))
            conn.commit()
    #endregion

    #region Leseoperationen
    def get_active_modules_config(self) -> list[dict[str, Any]]:
        '''
        Gibt alle aktiven Module aus 'modules' zurück, damit der Jobmanager seinen Abruf-Plan planen kann
        '''
        pool = self._ensure_pool()
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT\
                        module_name,\
                        display_title,\
                        poll_interval_sec,\
                        display_order,\
                        current_slot,\
                        updated_at\
                    FROM modules\
                    WHERE is_active = TRUE\
                    ORDER BY display_order ASC, module_name ASC;")
                return list(cur.fetchall())

    
    def get_active_static_entries(self) -> list[dict[str, Any]]:
        '''
        Gibt alle aktuell gültigen und aktiven Einträge aus 'static_entries' zurück
        '''
        pool = self._ensure_pool()
        with pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, category, title, content, valid_from, valid_until, created_at\
                    FROM static_entries\
                    WHERE is_active = TRUE\
                    AND valid_from <= CURRENT_DATE\
                    AND (valid_until IS NULL OR valid_until >= CURRENT_DATE)\
                    ORDER BY created_at DESC;")
                return list(cur.fetchall())
    #endregion
