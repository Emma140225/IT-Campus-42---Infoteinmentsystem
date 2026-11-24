'''
event_contract.py
@EPaulus
'''

from typing import Literal, TypedDict

# Verbindlicher PostgreSQL NOTIFY-Kanal
PG_NOTIFY_CHANNEL = "terminal_updates"

# Heartbeat-nterval in sekunden
SSE_HEARTBEAT_INTERVAL_SEC = 15

class DataUpdatedEvent(TypedDict):
    event: Literal["data_updated"]
    modules: str                # Modulname
    slot: str                   # Ringpuffernummer
    timestamp: str              # Timestamp aus fetched_at

class ConfigUpdatedEvent(TypedDict):
    event: Literal["config_updated"]
    module: str                 # Modulname
    is_active: bool             # Neuer Status

class StaticUpdatedEvent(TypedDict):
    event: Literal["static_updated"]
    id: int                     # ID des Eintrags in static_entries

TerminalEvent = DataUpdatedEvent | ConfigUpdatedEvent | StaticUpdatedEvent