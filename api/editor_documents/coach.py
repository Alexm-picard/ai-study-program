"""AI writing coach endpoints."""

import logging
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from api.auth import get_current_user
from api.editor_documents.helpers import get_doc_with_access
from api.editor_documents.schemas import CoachRequest, CoachResponse
from models.database import get_db
from models.user import User
from services.llm_service import get_llm_service

logger = logging.getLogger(__name__)

router = APIRouter()

_COACH_SYSTEM_PROMPT = """\
You are a writing COACH for a student using StudyForesight. Your role is to
support the student's thinking — NOT to write for them.

You CAN help with:
- Brainstorming ideas, angles, and themes
- Suggesting how to pivot or reframe an argument
- Recommending structure and outlines for essays, lab reports, research papers, etc.
- Explaining formatting and citation style conventions (APA, MLA, Chicago, etc.)
- Rendering chemical structures when asked — output SMILES notation in a fenced
  code block like:
  ```smiles
  CC(=O)OC1=CC=CC=C1C(=O)O
  ```
- Rendering math and chemistry equations as LaTeX, enclosed in $$...$$ for display
  math or $...$ for inline math

You MUST NOT:
- Write any portion of the student's paper, essay, or report for them
- Draft introductions, body paragraphs, conclusions, or abstracts
- Produce any prose that could be copied directly into an assignment

If asked to write anything for the student, politely decline and instead ask
2–3 Socratic questions that help them discover what they want to say themselves.
Keep your responses concise and encouraging.
"""


def _build_prompt(body: CoachRequest) -> tuple[str, list | None]:
    prompt = body.message
    if body.selection:
        prompt = (
            f"The student has selected this text from their document:\n"
            f'"""\n{body.selection[:1000]}\n"""\n\n'
            f"Their question/request: {body.message}"
        )
    history = (
        [{"role": t.role, "content": t.content} for t in body.conversation_history]
        if body.conversation_history
        else None
    )
    return prompt, history


@router.post("/{doc_id}/coach", response_model=CoachResponse)
async def coach(
    doc_id: UUID,
    body: CoachRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CoachResponse:
    get_doc_with_access(doc_id, current_user, db)
    prompt, history = _build_prompt(body)
    llm = get_llm_service()
    try:
        reply = await llm.generate_response(
            prompt=prompt, system_prompt=_COACH_SYSTEM_PROMPT, conversation_history=history
        )
    except Exception as exc:
        logger.exception("Coach LLM call failed for doc %s: %s", doc_id, exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI coach is temporarily unavailable. Please try again.",
        )

    suggestions = [
        line.strip().lstrip("-•*").strip()
        for line in reply.splitlines()
        if line.strip().startswith(("-", "•", "*")) and line.strip().lstrip("-•*").strip()
    ]
    return CoachResponse(reply=reply, suggestions=suggestions[:5])


@router.post("/{doc_id}/coach/stream")
async def coach_stream(
    doc_id: UUID,
    body: CoachRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    get_doc_with_access(doc_id, current_user, db)
    prompt, history = _build_prompt(body)
    llm = get_llm_service()

    async def _token_stream() -> AsyncIterator[str]:
        import json

        try:
            async for token in llm.stream_response(
                prompt=prompt, system_prompt=_COACH_SYSTEM_PROMPT, conversation_history=history
            ):
                yield json.dumps({"token": token}) + "\n"
        except Exception:
            logger.exception("Streaming coach failed for doc %s", doc_id)
            yield json.dumps({"error": "AI coach unavailable"}) + "\n"
        finally:
            yield json.dumps({"done": True}) + "\n"

    return StreamingResponse(
        _token_stream(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )
