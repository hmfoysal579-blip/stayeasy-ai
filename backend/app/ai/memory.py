"""Short-term memory retrieval (Step 5.2).

Returns a bounded, chronologically-ordered list of completed exchanges
(user message + assistant response) from the current conversation.

Dangling user messages (persisted user messages with no following
assistant response) are excluded — they represent failed provider
turns and should not appear in AI history.

The caller (chat.py) has already verified ownership via Step 5.1's
strict rule before calling this function. This module re-verifies
defensively.

Bounded to protect the provider context window:
- DEFAULT_MAX_MESSAGES = 20 (up to 10 completed exchanges)
- DEFAULT_MAX_HISTORY_CHARS = 12000 (≈3000 tokens at ~4 chars/token)

The current user message is not in the DB when this function runs
(chat.py persists it AFTER building the messages array), so it cannot
be duplicated in history.
"""
from typing import List
from sqlalchemy.orm import Session

from backend.app.database.models.conversation import Conversation
from backend.app.database.models.message import Message
from backend.app.database.models.user import User


DEFAULT_MAX_MESSAGES = 20
DEFAULT_MAX_HISTORY_CHARS = 12000


def get_conversation_history(
    db: Session,
    conversation: Conversation,
    current_user: User,
    max_messages: int = DEFAULT_MAX_MESSAGES,
    max_history_chars: int = DEFAULT_MAX_HISTORY_CHARS,
) -> List[Message]:
    """Fetch completed (user, assistant) exchanges from a conversation.

    Args:
        db: SQLAlchemy session
        conversation: already-verified conversation ORM object
        current_user: authenticated user (from get_current_user)
        max_messages: max completed messages to return (default 20)
        max_history_chars: max combined content length (default 12000)

    Returns:
        Chronological list of Message objects with roles 'user' or
        'assistant'. Oldest message first. Empty list if no completed
        exchanges exist. Never includes dangling user messages or
        orphan assistants.

    Security:
        Re-verifies strict ownership defensively (in addition to the
        check already performed by the caller). Returns [] if the
        conversation does not match current_user's scope.
    """
    # Defense-in-depth: verify conversation ownership matches current_user scope
    if conversation.user_id != current_user.id:
        return []
    if conversation.hotel_id != current_user.hotel_id:
        return []

    # Fetch up to 2x max_messages newest raw messages.
    # 2x headroom is enough to yield max_messages completed pairs even if
    # some messages are dangling (unpaired user messages).
    raw_limit = max_messages * 2
    raw = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(raw_limit)
        .all()
    )
    # raw is newest-first

    # Filter to consecutive (user -> assistant) pairs.
    # Chronologically: user_N followed by assistant_N.
    # In newest-first order: assistant at i, user at i+1 form a pair.
    completed: List[Message] = []
    i = 0
    while i < len(raw):
        if (
            i + 1 < len(raw)
            and raw[i].role == "assistant"
            and raw[i + 1].role == "user"
        ):
            completed.append(raw[i])      # assistant (newer in this pair)
            completed.append(raw[i + 1])  # user (older in this pair)
            i += 2
        else:
            # Dangling user or orphan assistant or window-edge cut
            i += 1
    # completed is newest-first: [asst_N, user_N, asst_N-1, user_N-1, ...]

    # Trim by combined char budget, in complete pairs (newest-first).
    # Dropping whole pairs avoids leaving orphan messages in the result.
    trimmed: List[Message] = []
    total_chars = 0
    i = 0
    while i + 1 < len(completed):
        pair_chars = len(completed[i].content) + len(completed[i + 1].content)
        if total_chars + pair_chars > max_history_chars:
            break
        total_chars += pair_chars
        trimmed.append(completed[i])
        trimmed.append(completed[i + 1])
        i += 2

    # Cap at max_messages (take newest — they are at the front)
    if len(trimmed) > max_messages:
        trimmed = trimmed[:max_messages]

    # Reverse to chronological order
    trimmed.reverse()
    return trimmed
