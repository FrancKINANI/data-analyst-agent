"""Erreurs d'arrêt qui doivent remonter jusqu'à la requête HTTP."""

from __future__ import annotations


class AbortRun(RuntimeError):
    """Arrête un run sans convertir la cause en échec ordinaire."""
