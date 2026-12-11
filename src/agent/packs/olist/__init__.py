"""Pack Olist : premier domaine de données de l'agent.

Le simple fait d'importer ce paquet enregistre sa source et ses outils.
"""

from __future__ import annotations

from agent.packs.olist import schema
from agent.packs.olist.source import OLIST
from agent.packs.olist import tools  # noqa: F401  (enregistre les outils)

__all__ = ["OLIST", "schema", "tools"]
