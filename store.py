from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import Lock
from typing import Any


SCOPES = ("category", "merchant", "customer", "trigger")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ConversationState:
    conversation_id: str
    merchant_id: str | None
    customer_id: str | None
    suppression_key: str | None = None
    last_sent_at: datetime | None = None
    last_bot_message: str | None = None
    message_history: list[str] = field(default_factory=list)
    auto_reply_streak: int = 0
    ended: bool = False


class InMemoryStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._contexts: dict[str, dict[str, dict[str, Any]]] = {scope: {} for scope in SCOPES}
        self._suppression_seen: set[str] = set()
        self._conversations: dict[str, ConversationState] = {}

    def counts(self) -> dict[str, int]:
        with self._lock:
            return {scope: len(values) for scope, values in self._contexts.items()}

    def upsert_context(self, scope: str, context_id: str, version: int, payload: dict[str, Any]) -> tuple[bool, int | None]:
        with self._lock:
            current = self._contexts[scope].get(context_id)
            if current and current["version"] >= version:
                return False, current["version"]
            self._contexts[scope][context_id] = {"version": version, "payload": payload, "stored_at": utc_now_iso()}
            return True, None

    def get_payload(self, scope: str, context_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._contexts[scope].get(context_id)
            return row["payload"] if row else None

    def get_trigger(self, trigger_id: str) -> dict[str, Any] | None:
        return self.get_payload("trigger", trigger_id)

    def all_merchants(self) -> list[dict[str, Any]]:
        with self._lock:
            return [row["payload"] for row in self._contexts["merchant"].values()]

    def was_suppressed(self, key: str | None) -> bool:
        if not key:
            return False
        with self._lock:
            return key in self._suppression_seen

    def mark_suppressed(self, key: str | None) -> None:
        if not key:
            return
        with self._lock:
            self._suppression_seen.add(key)

    def get_or_create_conversation(
        self, conversation_id: str, merchant_id: str | None, customer_id: str | None
    ) -> ConversationState:
        with self._lock:
            state = self._conversations.get(conversation_id)
            if state:
                return state
            state = ConversationState(conversation_id=conversation_id, merchant_id=merchant_id, customer_id=customer_id)
            self._conversations[conversation_id] = state
            return state

    def get_conversation(self, conversation_id: str) -> ConversationState | None:
        with self._lock:
            return self._conversations.get(conversation_id)

    def remember_sent_message(self, conversation_id: str, body: str, sent_at: datetime, suppression_key: str | None = None) -> None:
        with self._lock:
            state = self._conversations.get(conversation_id)
            if not state:
                return
            state.message_history.append(body)
            state.last_sent_at = sent_at
            state.last_bot_message = body
            if suppression_key:
                state.suppression_key = suppression_key

    def mark_conversation_ended(self, conversation_id: str) -> None:
        with self._lock:
            state = self._conversations.get(conversation_id)
            if state:
                state.ended = True
                if state.suppression_key:
                    self._suppression_seen.add(state.suppression_key)
