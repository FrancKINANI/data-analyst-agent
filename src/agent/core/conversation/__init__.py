"""Mémoire conversationnelle (ADR-013).

Le stockage vit dans le cœur, sans dépendance à un domaine : il ignore Olist.
"""

from agent.core.conversation.models import Conversation, ConversationSummary, Turn
from agent.core.conversation.store import DEFAULT_RECENT_LIMIT, ConversationStore

__all__ = [
    "Conversation",
    "ConversationStore",
    "ConversationSummary",
    "DEFAULT_RECENT_LIMIT",
    "Turn",
]
