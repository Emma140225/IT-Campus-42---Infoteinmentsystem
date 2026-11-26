# module_loader.py
# @M.Volkmer

import importlib
import inspect
import logging
import pkgutil
from types import ModuleType

from core.base_api_module import BaseAPIModule

logger = logging.getLogger(__name__)


def discover_modules(package: ModuleType) -> list[BaseAPIModule]:
    """
    Durchsucht das übergebene Python-Paket (z. B. `modules`) nach allen konkreten
    Unterklassen von BaseAPIModule, instanziiert sie mit ihren Standardwerten
    und gibt sie als Liste zurück (Open-Closed Principle).
    """
    discovered: list[BaseAPIModule] = []

    for module_info in pkgutil.iter_modules(package.__path__):
        # Private Hilfsdateien (z. B. __init__.py oder _helpers.py) überspringen
        if module_info.name.startswith("_"):
            continue

        full_module_name = f"{package.__name__}.{module_info.name}"

        # 1. Schutz beim Importieren der Modul-Datei (z. B. bei Syntax-/Importfehlern)
        try:
            imported_module = importlib.import_module(full_module_name)
        except Exception as exc:
            logger.error("Fehler beim Importieren von %s: %s", full_module_name, exc)
            continue

        for _, obj in inspect.getmembers(imported_module, inspect.isclass):
            if (
                issubclass(obj, BaseAPIModule)
                and obj is not BaseAPIModule
                and obj.__module__ == imported_module.__name__
                and getattr(obj, "enabled", True)
            ):
                # 2. Schutz beim Instanziieren der Modul-Klasse
                try:
                    instance = obj()
                    discovered.append(instance)
                    logger.info(
                        "Modul per Auto-Discovery geladen: %s (%s)",
                        obj.__name__,
                        instance.module_name,
                    )
                except Exception as exc:
                    logger.error("Fehler beim Initialisieren von %s: %s", obj.__name__, exc)

    return discovered