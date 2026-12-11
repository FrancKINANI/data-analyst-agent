"""Packs de domaine : chaque pack déclare ses sources et ses outils.

Ajouter un domaine (autre base, autre schéma, fichiers, API) consiste à créer
`agent/packs/<nom>/` puis à l'importer ici. Rien à changer dans `agent/core`.
"""

from __future__ import annotations


def load_packs() -> None:
    """Importe les packs disponibles, ce qui les enregistre au chargement."""
    from agent.packs import olist  # noqa: F401  (effet de bord : enregistrement)
