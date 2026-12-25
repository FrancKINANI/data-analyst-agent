"""Pack Olist : premier domaine de données de l'agent.

Le simple fait d'importer ce paquet enregistre ses définitions d'indicateurs,
sa source et ses outils. Les définitions sont chargées **avant** `schema`, qui
n'en est qu'une vue : le registre sémantique est la source unique.
"""

from __future__ import annotations

from pathlib import Path

from agent.core.semantic import load_dimensions, load_measures

# Source unique des définitions (docs/knowledge/semantic-layer.md).
MEASURES_FILE = Path(__file__).with_name("measures.json")
DIMENSIONS_FILE = Path(__file__).with_name("dimensions.json")
load_measures(MEASURES_FILE)
load_dimensions(DIMENSIONS_FILE)

from agent.packs.olist import schema  # noqa: E402
from agent.packs.olist.source import OLIST  # noqa: E402
from agent.packs.olist import tools  # noqa: E402,F401  (enregistre les outils)
from agent.packs.olist import dimensions as dimension_tools  # noqa: E402
from agent.packs.olist.sql import validate_formulas  # noqa: E402

dimension_tools.register()

# Une définition `implemented` dont la formule n'est pas exploitable casse le
# chargement du pack : on ne découvre pas ce défaut à la première question.
validate_formulas()

# Capacité analytique sélectionnable par le modèle, à côté des capacités du cœur
# (introspection, découverte). Le parcours est enregistré ici, pas dans le cœur.
from agent.core.capabilities import Capability, register_capability  # noqa: E402

register_capability(
    Capability(
        name="revenue_comparison",
        kind="analysis",
        description=(
            "Compare le montant produit (revenue) entre deux périodes, avec la "
            "définition versionnée, les filtres et les limites."
        ),
        inputs=(
            "base_start",
            "base_end",
            "current_start",
            "current_end",
            "status_filter?",
        ),
        source_id=OLIST.id,
        measures=("revenue",),
    )
)

register_capability(
    Capability(
        name="converse",
        kind="conversation",
        description=(
            "Répond en langage naturel sur les données disponibles, ce qu'on peut "
            "en faire, la méthode d'analyse et les décisions à éclairer. Ne calcule "
            "aucun chiffre."
        ),
        inputs=(),
        source_id=OLIST.id,
    )
)

register_capability(
    Capability(
        name="revenue_evolution",
        kind="analysis",
        description=(
            "Expose le revenu produits mois par mois sur une période, sans "
            "prévision : série mensuelle existante, périodes absentes non fabriquées."
        ),
        inputs=("start_date", "end_date", "status_filter?"),
        source_id=OLIST.id,
        measures=("revenue",),
    )
)

register_capability(
    Capability(
        name="order_count",
        kind="analysis",
        description=(
            "Compte les commandes distinctes d'une période, avec la définition "
            "versionnée et les filtres de statut."
        ),
        inputs=("start_date", "end_date", "status_filter?"),
        source_id=OLIST.id,
        measures=("order_count",),
    )
)

__all__ = ["DIMENSIONS_FILE", "OLIST", "MEASURES_FILE", "schema", "tools"]
