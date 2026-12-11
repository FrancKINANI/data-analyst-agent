"""Couche agent : un cœur générique, des packs de domaine déclaratifs.

    agent/core/         aucune connaissance métier (registre, linter, exécution, découverte)
    agent/packs/<nom>/  un domaine : schéma, source, outils

Usage :

    from agent import load_packs
    load_packs()                       # enregistre les packs disponibles

    from agent.core import discovery
    discovery.list_data_sources()      # ce qui existe, et si c'est joignable
"""

from __future__ import annotations

__all__ = ["load_packs"]


def load_packs() -> None:
    """Enregistre toutes les sources et tous les outils des packs disponibles."""
    from agent.packs import load_packs as _load

    _load()
