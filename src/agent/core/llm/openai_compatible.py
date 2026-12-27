"""Client JSON pour toute API compatible OpenAI (dont NVIDIA NIM).

Aucun SDK : `urllib.request` de la bibliothèque standard suffit, ce qui évite une
dépendance lourde pour un seul appel HTTP.

Sécurité : la clé ne sort jamais de cet objet. Elle est envoyée dans l'en-tête
`Authorization`, n'est jamais journalisée et n'apparaît pas dans les exceptions.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable

from agent.core.llm.base import (
    LLMAuthError,
    LLMConfig,
    LLMInvalidResponse,
    LLMTimeout,
    LLMUnavailable,
)


class OpenAICompatibleLLM:
    """Implémente le contrat `LLM` au-dessus de `/chat/completions`."""

    def __init__(self, config: LLMConfig) -> None:
        self._config = config
        # Consommation du dernier appel réussi, quand le fournisseur la renvoie.
        self.last_usage: dict[str, Any] | None = None
        # Modèle qui a réellement servi le dernier appel (ou dernier tenté).
        self.last_model: str | None = None
        self.last_fallback_used: bool = False
        # Échecs d'accessibilité avant le succès (ou échec final), sans secret.
        self.last_attempt_errors: list[dict[str, str]] = []
        # Chaque requête fournisseur réellement tentée, avec son usage propre.
        # Un repli en produit deux : le budget et les traces lisent cette liste.
        self.last_attempts: list[dict[str, Any]] = []
        # Appelé avant chaque tentative réseau (réservation de budget).
        self._attempt_guard: Callable[[str], None] | None = None

    @classmethod
    def from_env(cls) -> "OpenAICompatibleLLM":
        """Instancie depuis l'environnement. Lève `LLMNotConfigured` si absent."""
        return cls(LLMConfig.from_env())

    @property
    def model(self) -> str:
        """Modèle configuré en principal, pour la télémétrie (jamais la clé)."""
        return self._config.model

    @property
    def fallback_model(self) -> str | None:
        """Modèle de repli configuré, sinon `None`."""
        return self._config.fallback_model

    @property
    def provider(self) -> str:
        return type(self).__name__

    def set_attempt_guard(
        self, guard: Callable[[str], None] | None
    ) -> Callable[[str], None] | None:
        """Installe un garde appelé avant chaque tentative réseau.

        Retourne le garde précédent pour que l'appelant puisse le restaurer.
        Le garde peut lever `BudgetExceeded` : aucune requête n'est alors émise.
        """
        previous = self._attempt_guard
        self._attempt_guard = guard
        return previous

    def _prices_for(
        self, model: str | None
    ) -> tuple[float | None, float | None]:
        if (
            model is not None
            and model != self._config.model
            and model == self._config.fallback_model
        ):
            return (
                self._config.fallback_price_input_per_m,
                self._config.fallback_price_output_per_m,
            )
        if model is not None and model not in (
            self._config.model,
            self._config.fallback_model,
        ):
            return (None, None)
        return (
            self._config.price_input_per_m,
            self._config.price_output_per_m,
        )

    def _estimate(
        self, model: str | None, prompt_tokens: int, completion_tokens: int
    ) -> float | None:
        price_in, price_out = self._prices_for(model)
        if price_in is None or price_out is None:
            return None
        return round(
            prompt_tokens / 1_000_000 * price_in
            + completion_tokens / 1_000_000 * price_out,
            6,
        )

    def estimate_cost(
        self, prompt_tokens: int, completion_tokens: int
    ) -> float | None:
        """Coût estimé du modèle configuré, si ses tarifs sont configurés."""
        return self._estimate(None, prompt_tokens, completion_tokens)

    def estimate_cost_for_model(
        self, model: str | None, prompt_tokens: int, completion_tokens: int
    ) -> float | None:
        """Coût estimé d'une tentative, avec les tarifs de son modèle."""
        return self._estimate(model, prompt_tokens, completion_tokens)

    def complete_json(self, system: str, user: str) -> dict[str, Any]:
        self.last_usage = None
        self.last_model = None
        self.last_fallback_used = False
        self.last_attempt_errors = []
        self.last_attempts = []

        models = [self._config.model]
        fallback = self._config.fallback_model
        if fallback and fallback != self._config.model:
            models.append(fallback)

        for index, model in enumerate(models):
            # Le garde précède toute requête réseau : la tentative de repli est
            # comptée et plafonnée comme la tentative principale.
            if self._attempt_guard is not None:
                self._attempt_guard(model)
            if index > 0:
                # Le repli n'est déclaré utilisé qu'une fois sa requête
                # réellement autorisée par le garde de budget.
                self.last_fallback_used = True
            self.last_usage = None
            attempt: dict[str, Any] = {
                "model": model,
                "status": "ok",
                "error": None,
                "error_kind": None,
                "usage": None,
            }
            self.last_attempts.append(attempt)
            self.last_model = model
            try:
                result = self._complete_with_model(model, system, user)
            except (LLMTimeout, LLMUnavailable) as error:
                # Le modèle principal est indisponible : tenter le repli une
                # seule fois, sur la même question. Les erreurs d'authentification
                # ou de réponse invalide ne déclenchent pas de repli.
                attempt["status"] = "error"
                attempt["error"] = str(error)
                attempt["error_kind"] = error.kind
                if isinstance(self.last_usage, dict):
                    attempt["usage"] = dict(self.last_usage)
                self.last_attempt_errors.append(
                    {"model": model, "error": str(error)}
                )
                if index + 1 < len(models):
                    continue
                raise
            except Exception as error:
                attempt["status"] = "error"
                attempt["error"] = str(error)
                attempt["error_kind"] = getattr(error, "kind", None)
                if isinstance(self.last_usage, dict):
                    attempt["usage"] = dict(self.last_usage)
                raise
            if isinstance(self.last_usage, dict):
                attempt["usage"] = dict(self.last_usage)
            return result

        # Inatteignable : `models` contient au moins le modèle principal.
        raise LLMUnavailable("Aucun modèle LLM n'est configuré.")

    def _timeout_for(self, model: str) -> float:
        """Délai du modèle tenté : le repli a le sien, distinct du principal."""
        if model == self._config.fallback_model and model != self._config.model:
            return self._config.fallback_timeout_s
        return self._config.timeout_s

    def _complete_with_model(
        self, model: str, system: str, user: str
    ) -> dict[str, Any]:
        payload = {
            "model": model,
            "temperature": self._config.temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": {"type": "json_object"},
        }
        body = json.dumps(payload).encode("utf-8")
        request = urllib.request.Request(
            f"{self._config.base_url}/chat/completions",
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": f"Bearer {self._config.api_key}",
            },
        )

        timeout_s = self._timeout_for(model)
        try:
            with urllib.request.urlopen(request, timeout=timeout_s) as response:
                raw = response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            # Le corps d'erreur d'un fournisseur peut contenir la clé : on ne le remonte pas.
            message = f"Le fournisseur a refusé la requête (HTTP {error.code})."
            if error.code in (401, 403):
                raise LLMAuthError(message) from None
            if error.code == 429 or error.code >= 500:
                raise LLMUnavailable(message) from None
            # 400/404/422 : la requête elle-même est refusée, la rejouer ne sert à rien.
            raise LLMInvalidResponse(message) from None
        except urllib.error.URLError as error:
            if isinstance(error.reason, TimeoutError):
                raise LLMTimeout(
                    f"Le modèle n'a pas répondu en {timeout_s:.0f} s."
                ) from None
            raise LLMUnavailable(f"Fournisseur injoignable : {error.reason}") from None
        except TimeoutError:
            raise LLMTimeout(
                f"Le modèle n'a pas répondu en {timeout_s:.0f} s."
            ) from None

        try:
            envelope = json.loads(raw)
            usage = envelope.get("usage")
            self.last_usage = usage if isinstance(usage, dict) else None
            content = envelope["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise LLMInvalidResponse(
                "Réponse du modèle illisible (enveloppe inattendue)."
            ) from error

        return _parse_json_content(content)


def _parse_json_content(content: Any) -> dict[str, Any]:
    """Extrait un objet JSON d'un contenu qui peut être encapsulé en texte."""
    if isinstance(content, dict):
        return content
    if not isinstance(content, str):
        raise LLMInvalidResponse("Le contenu du message n'est pas du texte.")

    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()

    try:
        parsed = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise LLMInvalidResponse(
                "Le modèle n'a pas renvoyé de JSON exploitable."
            ) from None
        try:
            parsed = json.loads(text[start : end + 1])
        except ValueError:
            raise LLMInvalidResponse(
                "Le modèle n'a pas renvoyé de JSON exploitable."
            ) from None

    if not isinstance(parsed, dict):
        raise LLMInvalidResponse(
            "Le modèle a renvoyé un JSON qui n'est pas un objet."
        )
    return parsed
