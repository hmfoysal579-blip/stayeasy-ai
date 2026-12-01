"""Chat API endpoint (Step 4.3).

Sends one user message through the OpenRouter client from Step 4.2 and
returns the assistant's reply. No conversation persistence, no system
prompts, no hotel context — those belong to Steps 4.4 and 4.5.
"""
from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.ai.exceptions import (
    OpenRouterAuthError,
    OpenRouterConfigError,
    OpenRouterConnectionError,
    OpenRouterDisabledError,
    OpenRouterError,
    OpenRouterRateLimitError,
    OpenRouterResponseError,
    OpenRouterServerError,
    OpenRouterTimeoutError,
)
from backend.app.ai.openrouter import OpenRouterClient
from backend.app.ai.prompts import get_system_prompt
from backend.app.config.settings import settings
from backend.app.database.models.user import User
from backend.app.schemas.chat import ChatMessageRequest, ChatMessageResponse, SourceReference
from backend.app.security.dependencies import get_current_user
from backend.app.middleware.rate_limit import chat_limiter
from backend.app.database import get_db
from backend.app.ai.context import build_hotel_context, ContextBuildError
from sqlalchemy.orm import Session
from datetime import datetime
from backend.app.database.models.conversation import Conversation
from backend.app.database.models.message import Message
from backend.app.ai.memory import get_conversation_history
from backend.app.ai.rag import (
    retrieve_document_context_with_sources,
    build_rag_message,
)
from backend.app.ai.long_term_memory import (
    get_long_term_memory,
    format_memory_for_provider,
)
from backend.app.tools.orchestrator import orchestrate_chat
import logging
logger = logging.getLogger(__name__)


router = APIRouter(tags=["chat"])


def _extract_assistant_content(data: dict) -> tuple[str, str]:
    """Extract the assistant content and the model the provider reported.

    Raises OpenRouterResponseError if the response shape is unusable.
    """
    try:
        choice = data["choices"][0]
        content = choice["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise OpenRouterResponseError(
            "Provider response is missing message content"
        ) from None

    if not isinstance(content, str) or not content.strip():
        raise OpenRouterResponseError(
            "Provider returned empty or non-string message content"
        )

    model = data.get("model") if isinstance(data, dict) else None
    if not isinstance(model, str) or not model:
        model = settings.ai_model or "unknown"

    return content, model


@router.post("", response_model=ChatMessageResponse, status_code=status.HTTP_200_OK)
async def chat(
    payload: ChatMessageRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Send one user message, receive one AI response.

    Requires authentication via `Authorization: Bearer <token>`.
    Does not persist any conversation. Does not carry hotel context.
    """
    # Phase 10.4: rate-limit chat per authenticated user (20 per 60s)
    _allowed, _retry = chat_limiter.is_allowed(
        f"chat:{current_user.id}", max_requests=20, window_seconds=60
    )
    if not _allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Try again in {_retry} seconds.",
            headers={"Retry-After": str(_retry)},
        )

    # Auth gate: any authenticated user may call this endpoint.
    # `current_user` is intentionally not used further — Step 4.3 does
    # not scope chat by hotel or by role. If future steps require
    # scoping, it will be added then with an explicit permission.
    _ = current_user

    # Step 5.1: resolve or create the conversation before anything else.
    if payload.conversation_id is None:
        conversation = Conversation(
            user_id=current_user.id,
            hotel_id=current_user.hotel_id,
        )
        try:
            db.add(conversation)
            db.commit()
            db.refresh(conversation)
        except Exception:
            db.rollback()
            raise HTTPException(status_code=500, detail="Failed to create conversation") from None
    else:
        # Step 5.1 finalization: strict ownership (user_id AND hotel_id,
        # NULL-safe). Chat append obeys the same rule as the read endpoints.
        q = db.query(Conversation).filter(
            Conversation.id == payload.conversation_id,
            Conversation.user_id == current_user.id,
        )
        if current_user.hotel_id is None:
            q = q.filter(Conversation.hotel_id.is_(None))
        else:
            q = q.filter(Conversation.hotel_id == current_user.hotel_id)
        conversation = q.first()
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")

    # Trusted system prompt inserted first (Step 4.4). Client cannot
    # override it — the request schema only accepts a user message.
    # Step 4.5: build hotel context from authenticated user's hotel.
    # Returns None for global users or if the hotel record is missing.
    try:
        hotel_context = build_hotel_context(db, current_user)
    except ContextBuildError:
        raise HTTPException(
            status_code=503,
            detail="Unable to load hotel context; please try again.",
        )

    system_prompt = get_system_prompt()
    messages = [{"role": "system", "content": system_prompt}]
    if hotel_context:
        messages.append({"role": "system", "content": hotel_context})
    # Step 5.3: long-term memory (bounded, marked untrusted user context).
    # Failure here must NOT break chat — log type only, continue.
    try:
        memory_items = get_long_term_memory(db, current_user)
        memory_text = format_memory_for_provider(memory_items)
        if memory_text:
            messages.append({"role": "user", "content": memory_text})
    except Exception as exc:
        logger.warning(
            "Long-term memory retrieval failed: %s", type(exc).__name__
        )

    # Phase 6.4/6.5: RAG retrieval with source metadata + evidence status.
    # Failure here must NOT break chat — log type only, continue.
    # For global users (hotel_id=None), RAG is skipped: both new
    # response fields stay None per the approved backward-compat rule.
    rag_sources: list[SourceReference] | None = None
    evidence_status: str | None = None
    if current_user.hotel_id is not None:
        rag_sources = []
        try:
            retrieval = await retrieve_document_context_with_sources(
                db, current_user, payload.message
            )
            evidence_status = retrieval.evidence_status
            if retrieval.chunks:
                messages.append({
                    "role": "user",
                    "content": build_rag_message(retrieval.chunks),
                })
                rag_sources = [
                    SourceReference(
                        filename=c.filename,
                        chunk_index=c.chunk_index,
                        similarity=c.similarity,
                    )
                    for c in retrieval.chunks
                ]
        except Exception as exc:
            logger.warning("RAG retrieval failed: %s", type(exc).__name__)
            evidence_status = "unavailable"

    # Step 5.2: bounded short-term memory (previous completed exchanges).
    # Current user message is NOT yet persisted (Step 5.1 two-commit
    # design commits it AFTER this point), so history cannot include it.
    history = get_conversation_history(db, conversation, current_user)
    for h in history:
        messages.append({"role": h.role, "content": h.content})

    messages.append({"role": "user", "content": payload.message})

    # Step 5.1 (commit #1): persist the user message BEFORE the provider call.
    # On provider failure, the user message remains — audit trail preserved.
    user_msg = Message(
        conversation_id=conversation.id,
        role="user",
        content=payload.message,
    )
    try:
        db.add(user_msg)
        conversation.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(user_msg)
    except Exception:
        db.rollback()
        raise HTTPException(status_code=500, detail="Failed to save user message") from None

    pending_conf_refs: list = []
    try:
        async with OpenRouterClient() as client:
            content, model = await orchestrate_chat(
                messages, current_user, db, client=client,
                pending_confirmations_out=pending_conf_refs,
            )
    except OpenRouterDisabledError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except OpenRouterConfigError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except OpenRouterAuthError as e:
        raise HTTPException(status_code=502, detail=str(e)) from None
    except OpenRouterRateLimitError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except OpenRouterServerError as e:
        raise HTTPException(status_code=502, detail=str(e)) from None
    except OpenRouterConnectionError as e:
        raise HTTPException(status_code=503, detail=str(e)) from None
    except OpenRouterTimeoutError as e:
        raise HTTPException(status_code=504, detail=str(e)) from None
    except OpenRouterResponseError as e:
        raise HTTPException(status_code=502, detail=str(e)) from None
    except OpenRouterError:
        raise HTTPException(status_code=500, detail="AI service error") from None
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Unexpected error while processing AI request",
        ) from None

    # Step 5.1 (commit #2): persist the assistant message AFTER provider success.
    # If this fails, return a safe server error rather than claiming success.
    asst_msg = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=content,
    )
    try:
        db.add(asst_msg)
        conversation.updated_at = datetime.utcnow()
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="AI response was generated but could not be saved",
        ) from None

    return ChatMessageResponse(
        response=content,
        provider=settings.ai_provider,
        model=model,
        conversation_id=conversation.id,
        sources=rag_sources,
        evidence_status=evidence_status,
        pending_confirmations=pending_conf_refs if pending_conf_refs else None,
    )
