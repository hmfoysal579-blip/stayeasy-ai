"""Conversation API endpoints (Step 5.1)."""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from backend.app.database import get_db
from backend.app.database.models.conversation import Conversation
from backend.app.database.models.message import Message
from backend.app.database.models.user import User
from backend.app.database.schemas.conversation import (
    ConversationResponse,
    ConversationDetailResponse,
    MessageResponse,
)
from backend.app.security.dependencies import get_current_user


router = APIRouter(tags=["conversations"])


def _filter_ownership(query, user: User):
    """Strict ownership: user_id must match AND hotel_id must match.

    NULL-safe: user.hotel_id is None -> require Conversation.hotel_id IS NULL.
    Otherwise require Conversation.hotel_id == user.hotel_id.
    Any scope change (hotel reassignment or global <-> scoped transition)
    revokes access to conversations created under the prior scope.
    """
    query = query.filter(Conversation.user_id == user.id)
    if user.hotel_id is None:
        query = query.filter(Conversation.hotel_id.is_(None))
    else:
        query = query.filter(Conversation.hotel_id == user.hotel_id)
    return query


@router.get("", response_model=List[ConversationResponse])
async def list_conversations(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List the authenticated user's conversations, newest first.

    limit: default 50, minimum 1, maximum 200. No offset pagination in 5.1.
    """
    q = db.query(Conversation, func.count(Message.id)).outerjoin(
        Message, Message.conversation_id == Conversation.id
    )
    q = _filter_ownership(q, current_user)
    rows = (
        q.group_by(Conversation.id)
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
        .limit(limit)
        .all()
    )
    return [
        ConversationResponse(
            id=conv.id,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            message_count=int(count or 0),
        )
        for conv, count in rows
    ]


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
async def get_conversation(
    conversation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve one of the authenticated user's conversations with messages.

    Returns 404 for cross-user, cross-scope, or missing conversation, to
    avoid existence disclosure consistent with project conventions.
    """
    q = db.query(Conversation).filter(Conversation.id == conversation_id)
    q = _filter_ownership(q, current_user)
    conv = q.first()
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msgs = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc(), Message.id.asc())
        .all()
    )
    return ConversationDetailResponse(
        id=conv.id,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[
            MessageResponse(
                id=m.id, role=m.role, content=m.content, created_at=m.created_at
            )
            for m in msgs
        ],
    )
