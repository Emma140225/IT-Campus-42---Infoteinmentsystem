# data_extractor.py
# @SvSe
# Kompatibilitäts-Modul: Reexportiert NexusDBManager als FrontendDataExtractor

from nexus_db_manager import (
    DEFAULT_TILE_CONFIGS,
    FrontendDataExtractor,
    NexusDBManager,
)

__all__ = [
    "DEFAULT_TILE_CONFIGS",
    "FrontendDataExtractor",
    "NexusDBManager",
]
