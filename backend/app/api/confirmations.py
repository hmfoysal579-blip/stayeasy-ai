"""Phase 7.4 — Tool confirmation API."""
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.database.models.user import User
from backend.app.database.schemas.tool_confirmation import (
    ConfirmationListResponse,
    ConfirmationResponse,
    ApproveResponse,
    RejectResponse,
)
from backend.app.confirmations.exceptions import ConfirmationError
from backend.app.confirmations.service import (
    list_pending,
    get_confirmation,
    approve_confirmation,
    reject_confirmation,
    to_public_response,
)
from backend.app.security.dependencies import get_current_user


router = APIRouter(tags=["confirmations"])


def _handle_error(exc: ConfirmationError) -> HTTPException:
    status_map = {
        "not_found": 404,
        "not_pending": 409,
        "already_processed": 409,
        "expired": 410,
        "hotel_required": 403,
        "unauthorized": 403,
        "invalid_arguments": 400,
        "unknown_tool": 400,
        "not_action": 400,
        "corrupt_arguments": 500,
        "execution_failed": 500,
        "no_handler": 500,
    }
    return HTTPException(
        status_code=status_map.get(exc.code, 400),
        detail=exc.message,
    )


@router.get("", response_model=ConfirmationListResponse)
async def list_confirmations(
    limit: int = Query(default=50, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = list_pending(db, current_user, limit=limit)
    return ConfirmationListResponse(
        items=[to_public_response(c) for c in items],
        count=len(items),
    )


@router.get("/{confirmation_id}", response_model=ConfirmationResponse)
async def get_one(
    confirmation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        conf = get_confirmation(db, current_user, confirmation_id)
    except ConfirmationError as exc:
        raise _handle_error(exc) from None
    return to_public_response(conf)


@router.post("/{confirmation_id}/approve", response_model=ApproveResponse)
async def approve(
    confirmation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = approve_confirmation(db, current_user, confirmation_id)
    except ConfirmationError as exc:
        raise _handle_error(exc) from None
    return ApproveResponse(
        id=confirmation_id,
        status=result["status"],
        message="Action executed successfully.",
        result=result.get("result"),
    )


@router.post("/{confirmation_id}/reject", response_model=RejectResponse)
async def reject(
    confirmation_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = reject_confirmation(db, current_user, confirmation_id)
    except ConfirmationError as exc:
        raise _handle_error(exc) from None
    return RejectResponse(
        id=confirmation_id,
        status=result["status"],
        message="Action rejected. No changes were made.",
    )
