"""Couche LLM : contrat minimal, indépendant du fournisseur.

Aucun module métier n'importe un SDK : il reçoit un objet qui sait produire du
JSON structuré. Le fournisseur (NVIDIA NIM, OpenAI, local) est un détail de
configuration, pas une dépendance du code métier.
"""

from __future__ import annotations

from agent.core.llm.base import (
    LLM,
    LLMAuthError,
    LLMConfig,
    LLMError,
    LLMInvalidResponse,
    LLMNotConfigured,
    LLMTimeout,
    LLMUnavailable,
)
from agent.core.llm.openai_compatible import OpenAICompatibleLLM, _parse_json_content
from agent.core.llm.tracing import TracedLLM

__all__ = [
    "LLM",
    "LLMAuthError",
    "LLMConfig",
    "LLMError",
    "LLMInvalidResponse",
    "LLMNotConfigured",
    "LLMTimeout",
    "LLMUnavailable",
    "OpenAICompatibleLLM",
    "TracedLLM",
]
