"""Mémoire de conversation : tours structurés, bornés, isolés par thread.

Spécifié par ADR-013. La mémoire ne contient que des paramètres validés et des
résultats agrégés — jamais la réponse complète, jamais un secret.
"""

from __future__ import annotations

import sqlite3

from agent.core.conversation import ConversationStore


def test_append_assigns_sequential_indexes(tmp_path) -> None:
    store = ConversationStore(tmp_path / "conversations.sqlite3")

    first = store.append_turn("t1", "revenu T1 2018", run_id="r1")
    second = store.append_turn("t1", "et le T1 2017 ?", run_id="r2")

    assert (first.index, second.index) == (1, 2)
    assert [turn.question for turn in store.recent_turns("t1")] == [
        "revenu T1 2018",
        "et le T1 2017 ?",
    ]
    store.close()


def test_recent_turns_is_bounded_and_chronological(tmp_path) -> None:
    store = ConversationStore(tmp_path / "conversations.sqlite3")
    for index in range(5):
        store.append_turn("t1", f"question {index}")

    recent = store.recent_turns("t1", limit=2)

    assert [turn.question for turn in recent] == ["question 3", "question 4"]
    store.close()


def test_threads_do_not_share_state(tmp_path) -> None:
    store = ConversationStore(tmp_path / "conversations.sqlite3")
    store.append_turn("a", "question A")
    store.append_turn("b", "question B")

    assert [turn.question for turn in store.recent_turns("a")] == ["question A"]
    assert [turn.question for turn in store.recent_turns("b")] == ["question B"]
    assert store.recent_turns("inconnu") == []
    store.close()


def test_turn_payload_round_trips(tmp_path) -> None:
    path = tmp_path / "conversations.sqlite3"
    store = ConversationStore(path)
    periods = {
        "base": ["2017-01-01", "2017-03-31"],
        "current": ["2018-01-01", "2018-03-31"],
        "status_filter": "delivered",
    }
    result = {"change": {"relative_percent": 276.93}, "currency": "BRL"}

    store.append_turn(
        "t1",
        "compare T1 2017 et T1 2018",
        rewritten_question="compare le revenu du T1 2017 et du T1 2018",
        periods=periods,
        result=result,
        run_id="run-1",
    )
    store.close()

    reopened = ConversationStore(path)
    [turn] = reopened.recent_turns("t1")
    assert turn.rewritten_question == "compare le revenu du T1 2017 et du T1 2018"
    assert turn.periods == periods
    assert turn.result == result
    assert turn.run_id == "run-1"
    reopened.close()


def test_conversation_summary_is_persisted(tmp_path) -> None:
    store = ConversationStore(tmp_path / "conversations.sqlite3")
    assert store.get_conversation("t1").summary is None

    store.set_summary("t1", "L'utilisateur compare des trimestres de revenu.")
    store.append_turn("t1", "question")

    conversation = store.get_conversation("t1")
    assert conversation.summary == "L'utilisateur compare des trimestres de revenu."
    assert len(conversation.turns) == 1
    store.close()


def test_unknown_conversation_is_a_valid_empty_object(tmp_path) -> None:
    store = ConversationStore(tmp_path / "conversations.sqlite3")
    conversation = store.get_conversation("jamais-vu")
    assert conversation.thread_id == "jamais-vu"
    assert conversation.turns == []
    assert conversation.summary is None
    store.close()


def test_same_thread_id_is_isolated_by_tenant_and_user(tmp_path) -> None:
    store = ConversationStore(tmp_path / "conversations.sqlite3")
    store.append_turn(
        "shared-id", "question A", user_id="user-a", tenant_id="tenant"
    )
    store.append_turn(
        "shared-id", "question B", user_id="user-b", tenant_id="tenant"
    )

    [turn_a] = store.recent_turns(
        "shared-id", user_id="user-a", tenant_id="tenant"
    )
    [turn_b] = store.recent_turns(
        "shared-id", user_id="user-b", tenant_id="tenant"
    )

    assert turn_a.question == "question A"
    assert turn_b.question == "question B"
    assert store.get_conversation(
        "shared-id", user_id="user-c", tenant_id="tenant"
    ) is None
    store.close()


def test_legacy_conversations_migrate_to_the_local_owner(tmp_path) -> None:
    path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(path) as connection:
        connection.executescript(
            """
            CREATE TABLE conversations (
                thread_id TEXT PRIMARY KEY,
                summary TEXT,
                updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE turns (
                thread_id TEXT NOT NULL,
                turn_index INTEGER NOT NULL,
                question TEXT NOT NULL,
                rewritten_question TEXT,
                periods_json TEXT,
                result_json TEXT,
                run_id TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (thread_id, turn_index)
            );
            INSERT INTO conversations (thread_id, summary)
            VALUES ('old-thread', 'legacy summary');
            INSERT INTO turns (thread_id, turn_index, question)
            VALUES ('old-thread', 1, 'legacy question');
            """
        )

    store = ConversationStore(path)
    conversation = store.get_conversation("old-thread")

    assert conversation is not None
    assert conversation.summary == "legacy summary"
    assert [turn.question for turn in conversation.turns] == ["legacy question"]
    assert store.get_conversation(
        "old-thread", user_id="other-user", tenant_id="other-tenant"
    ) is None
    store.close()
