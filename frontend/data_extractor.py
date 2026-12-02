# data_extractor.py
# @SvSe
# Kompatibilitäts-Modul: Reexportiert NexusDBManager als FrontendDataExtractor

# Importiert die zentralen Klassen und Standardkonfigurationen aus nexus_db_manager
from nexus_db_manager import (
    DEFAULT_TILE_CONFIGS,
    FrontendDataExtractor,
    NexusDBManager,
)

# Definiert die öffentlich exportierten Symbole für bestehende Importe
__all__ = [
    "DEFAULT_TILE_CONFIGS",
    "FrontendDataExtractor",
    "NexusDBManager",
]
