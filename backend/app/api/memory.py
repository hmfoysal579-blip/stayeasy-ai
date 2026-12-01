"""Memory API endpoints (Step 5.3)."""
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.memory_item import MemoryItem
from backend.app.database.models.conversation import Conversation
from backend.app.database.models.user import User
from backend.app.database.schemas.memory_item import (
    MemoryCreate,
    MemoryResponse,
)
from backend.app.security.dependencies import get_current_user
from backend.app.ai.long_term_memory import HOTEL_MEMORY_READ_ROLES


router = APIRouter(tags=["memory"])

HOTEL_MEMORY_CREATE_ROLES = ("admin", "manager")


def _validate_source_conversation(
    db: Session, conversation_id: int, current_user: User
) -> None:
    """Raise 404 if the referenced conversation is not accessible to caller."""
    q = db.query(Conversation).filter(
        Conversation.id == conversation_id,
        Conversation.user_id == current_user.id,
    )
    if current_user.hotel_id is None:
        q = q.filter(Conversation.hotel_id.is_(None))
    else:
        q = q.filter(Conversation.hotel_id == current_user.hotel_id)
    if not q.first():
        raise HTTPException(status_code=404, detail="Source conversation not found")


@router.post("", response_model=MemoryResponse, status_code=201)
async def create_memory(
    payload: MemoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create one memory item. Owner identity is derived from authentication."""
    # Derive ownership
    if payload.scope == "user":
        user_id = current_user.id
        hotel_id = None
    elif payload.scope == "hotel":
        if current_user.role not in HOTEL_MEMORY_CREATE_ROLES:
            raise HTTPException(
                status_code=403,
                detail="Only admin or manager may create hotel-scoped memory",
            )
        if current_user.hotel_id is None:
            raise HTTPException(
                status_code=400,
                detail="Cannot create hotel-scoped memory without a hotel",
            )
        user_id = None
        hotel_id = current_user.hotel_id
    else:
        # Pydantic Literal already restricts scope — defensive
        raise HTTPException(status_code=422, detail="Invalid scope")

    # Optional source conversation validation
    if payload.source_conversation_id is not None:
        _validate_source_conversation(
            db, payload.source_conversation_id, current_user
        )

    memory = MemoryItem(
        scope=payload.scope,
        user_id=user_id,
        hotel_id=hotel_id,
        category=payload.category,
        content=payload.content,
        source_conversation_id=payload.source_conversation_id,
        created_by_user_id=current_user.id,
        is_active=True,
    )

    try:
        db.add(memory)
        db.commit()
        db.refresh(memory)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to save memory") from None

    return memory


@router.get("", response_model=List[MemoryResponse])
async def list_memory(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List memory the caller is authorized to see.

    - User's own user-scoped memory (always).
    - Hotel-scoped memory for current hotel (admin/manager/reception only).
    """
    user_items = (
        db.query(MemoryItem)
        .filter(
            MemoryItem.scope == "user",
            MemoryItem.user_id == current_user.id,
            MemoryItem.is_active == True,  # noqa: E712
        )
        .order_by(MemoryItem.created_at.desc(), MemoryItem.id.desc())
        .limit(limit)
        .all()
    )

    hotel_items: List[MemoryItem] = []
    if (
        current_user.role in HOTEL_MEMORY_READ_ROLES
        and current_user.hotel_id is not None
    ):
        hotel_items = (
            db.query(MemoryItem)
            .filter(
                MemoryItem.scope == "hotel",
                MemoryItem.hotel_id == current_user.hotel_id,
                MemoryItem.is_active == True,  # noqa: E712
            )
            .order_by(MemoryItem.created_at.desc(), MemoryItem.id.desc())
            .limit(limit)
            .all()
        )

    return user_items + hotel_items


# ===========================================================================
# Step 5.4 — Memory Controls (soft-deactivation)
# ===========================================================================
# Route registration order matters:
#   /hotel and /hotel/{id} MUST be registered BEFORE /{id}
#   so that DELETE /api/memory/hotel is not swallowed by /{memory_id}.


@router.delete("/hotel", status_code=200)
async def clear_hotel_memory(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft-delete all hotel-scoped memories for the caller's own hotel.

    Authorization: admin only (Option A approved by mentor).
    Does not touch user-scoped memories. Does not touch other hotels.
    """
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="Only admin may clear hotel memory",
        )
    if current_user.hotel_id is None:
        raise HTTPException(
            status_code=400,
            detail="No hotel associated with user",
        )
    try:
        count = (
            db.query(MemoryItem)
            .filter(
                MemoryItem.hotel_id == current_user.hotel_id,
                MemoryItem.scope == "hotel",
                MemoryItem.is_active == True,  # noqa: E712
            )
            .update(
                {"is_active": False, "updated_at": datetime.utcnow()},
                synchronize_session=False,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to clear memory") from None
    return {"detail": "Hotel memory cleared", "count": int(count)}


@router.delete("/hotel/{memory_id}", status_code=200)
async def deactivate_hotel_memory(
    memory_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft-delete one hotel-scoped memory (admin or manager only)."""
    if current_user.role not in HOTEL_MEMORY_CREATE_ROLES:
        raise HTTPException(
            status_code=403,
            detail="Only admin or manager may deactivate hotel memory",
        )
    if current_user.hotel_id is None:
        raise HTTPException(
            status_code=400,
            detail="No hotel associated with user",
        )
    m = (
        db.query(MemoryItem)
        .filter(
            MemoryItem.id == memory_id,
            MemoryItem.hotel_id == current_user.hotel_id,
            MemoryItem.scope == "hotel",
            MemoryItem.is_active == True,  # noqa: E712
        )
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Memory not found")
    try:
        m.is_active = False
        m.updated_at = datetime.utcnow()
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to deactivate memory") from None
    return {"detail": "Hotel memory deactivated", "id": m.id}


@router.delete("/{memory_id}", status_code=200)
async def deactivate_user_memory(
    memory_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft-delete one of the caller's own user-scoped memories."""
    m = (
        db.query(MemoryItem)
        .filter(
            MemoryItem.id == memory_id,
            MemoryItem.user_id == current_user.id,
            MemoryItem.scope == "user",
            MemoryItem.is_active == True,  # noqa: E712
        )
        .first()
    )
    if not m:
        raise HTTPException(status_code=404, detail="Memory not found")
    try:
        m.is_active = False
        m.updated_at = datetime.utcnow()
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to deactivate memory") from None
    return {"detail": "Memory deactivated", "id": m.id}


@router.delete("", status_code=200)
async def clear_user_memory(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Soft-delete all of the caller's own user-scoped memories.

    Does not touch hotel-scoped memories. Does not touch other users.
    """
    try:
        count = (
            db.query(MemoryItem)
            .filter(
                MemoryItem.user_id == current_user.id,
                MemoryItem.scope == "user",
                MemoryItem.is_active == True,  # noqa: E712
            )
            .update(
                {"is_active": False, "updated_at": datetime.utcnow()},
                synchronize_session=False,
            )
        )
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to clear memory") from None
    return {"detail": "User memory cleared", "count": int(count)}
