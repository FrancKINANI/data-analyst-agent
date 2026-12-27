"""Contrat du fournisseur de langage et configuration.

Règles de sécurité (`docs/security.md`) :

- la clé d'API est lue dans l'environnement, jamais écrite dans le code ni dans
  un fichier du dépôt ;
- elle n'apparaît dans aucune erreur, aucun log, aucune trace ;
- `.env` n'est jamais lu par le code : c'est à l'opérateur d'exporter la variable.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


class LLMError(RuntimeError):
    """Échec d'appel au modèle : réseau, quota, réponse inexploitable.

    `kind` alimente la traduction HTTP et le journal ; `retryable` décide si un
    nouvel appel identique a un sens. Une réponse inexploitable n'est pas
    transitoire : la réessayer ne ferait que multiplier le coût.
    """

    kind = "provider_error"
    retryable = False


class LLMNotConfigured(LLMError):
    """Aucune clé fournie : le service doit répondre explicitement, pas deviner."""

    kind = "provider_not_configured"


class LLMUnavailable(LLMError):
    """Fournisseur injoignable, surcharge ou quota : panne transitoire."""

    kind = "provider_unavailable"
    retryable = True


class LLMTimeout(LLMError):
    """Le fournisseur n'a pas répondu dans le délai : panne transitoire."""

    kind = "provider_timeout"
    retryable = True


class LLMAuthError(LLMError):
    """Clé refusée ou droits insuffisants : rejouer ne change rien."""

    kind = "provider_auth"


class LLMInvalidResponse(LLMError):
    """Réponse illisible, incomplète ou hors schéma."""

    kind = "provider_invalid_response"


@dataclass(frozen=True)
class LLMConfig:
    """Configuration lue dans l'environnement au moment de l'usage."""

    # Jamais dans un repr, un log ou une trace d'exception de test.
    api_key: str = field(repr=False)
    base_url: str = "https://integrate.api.nvidia.com/v1"
    model: str = "nvidia/nemotron-3.5-super-vl-120b-a12b"
    # Repli optionnel si le modèle principal est indisponible (panne, 429/5xx,
    # délai dépassé). Une chaîne vide désactive le repli.
    fallback_model: str | None = "nvidia/nemotron-3.5-lightning-30b-a3b"
    timeout_s: float = 30.0
    # Le repli est un filet dégradé, pas un équivalent du principal : il a son
    # propre délai (lightning est mesuré 0/12 à 30 s mais 24/36 à 120 s).
    fallback_timeout_s: float = 120.0
    temperature: float = 0.0
    # Tarifs facultatifs, par million de tokens. Sans tarif configuré, aucun
    # coût n'est inventé : la télémétrie laisse `cost_usd` à null. Les tarifs du
    # repli restent distincts : un modèle de repli n'est pas facturé au prix du
    # principal, et un repli sans tarif connu laisse son coût à null.
    price_input_per_m: float | None = None
    price_output_per_m: float | None = None
    fallback_price_input_per_m: float | None = None
    fallback_price_output_per_m: float | None = None

    @classmethod
    def from_env(cls) -> LLMConfig:
        """Construit la configuration depuis `os.environ`.

        Raises:
            LLMNotConfigured: si aucune clé n'est disponible.
        """
        key = (
            os.environ.get("LLM_API_KEY")
            or os.environ.get("NVIDIA_NIM_API_KEY")
            or ""
        ).strip()
        if not key:
            raise LLMNotConfigured(
                "Aucune clé de modèle configurée. Exportez LLM_API_KEY "
                "(ou NVIDIA_NIM_API_KEY) avant de lancer le service."
            )
        def _price(*names: str) -> float | None:
            # `_PER_1M` est le nom documenté ; `_PER_M` reste accepté pour
            # compatibilité avec les configurations existantes.
            for name in names:
                raw = os.environ.get(name, "").strip()
                if not raw:
                    continue
                try:
                    value = float(raw)
                except ValueError:
                    return None
                return value if value >= 0 else None
            return None

        fallback_raw = os.environ.get("LLM_FALLBACK_MODEL", cls.fallback_model)
        fallback_model = fallback_raw.strip() if isinstance(fallback_raw, str) else None
        if not fallback_model:
            fallback_model = None

        return cls(
            api_key=key,
            base_url=os.environ.get("LLM_BASE_URL", cls.base_url).rstrip("/"),
            model=os.environ.get("LLM_MODEL", cls.model),
            fallback_model=fallback_model,
            timeout_s=float(os.environ.get("LLM_TIMEOUT_S", cls.timeout_s)),
            fallback_timeout_s=float(
                os.environ.get("LLM_FALLBACK_TIMEOUT_S", cls.fallback_timeout_s)
            ),
            temperature=float(os.environ.get("LLM_TEMPERATURE", cls.temperature)),
            price_input_per_m=_price(
                "LLM_PRICE_INPUT_PER_1M", "LLM_PRICE_INPUT_PER_M"
            ),
            price_output_per_m=_price(
                "LLM_PRICE_OUTPUT_PER_1M", "LLM_PRICE_OUTPUT_PER_M"
            ),
            fallback_price_input_per_m=_price(
                "LLM_FALLBACK_PRICE_INPUT_PER_1M",
                "LLM_FALLBACK_PRICE_INPUT_PER_M",
            ),
            fallback_price_output_per_m=_price(
                "LLM_FALLBACK_PRICE_OUTPUT_PER_1M",
                "LLM_FALLBACK_PRICE_OUTPUT_PER_M",
            ),
        )


@runtime_checkable
class LLM(Protocol):
    """Ce qu'une étape métier attend d'un modèle : du JSON, et rien d'autre."""

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        """Retourne un objet JSON. Lève `LLMError` si la réponse est inexploitable."""
        ...
