"""Support ticket endpoint — proxies to GitHub Issues API."""

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from api.auth import get_current_user
from api.config import settings
from models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/support", tags=["support"])


class SupportTicketRequest(BaseModel):
    title: str = Field(..., min_length=5, max_length=100)
    description: str = Field(..., min_length=10, max_length=2000)


class SupportTicketResponse(BaseModel):
    issue_number: int
    issue_url: str
    message: str


@router.post("/ticket", response_model=SupportTicketResponse, status_code=status.HTTP_201_CREATED)
async def create_support_ticket(
    body: SupportTicketRequest,
    current_user: User = Depends(get_current_user),
) -> SupportTicketResponse:
    """
    Create a GitHub Issue as a support ticket.
    Requires GITHUB_TOKEN and GITHUB_REPO env vars.
    """
    if not settings.github_token or not settings.github_repo:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Support tickets are not configured.",
        )

    issue_body = (
        f"{body.description}\n\n" f"---\n" f"*Submitted by user: `{current_user.clerk_user_id}`*"
    )

    headers = {
        "Authorization": f"Bearer {settings.github_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    payload = {
        "title": body.title,
        "body": issue_body,
        "labels": ["support", "user-submitted"],
    }

    async with httpx.AsyncClient(timeout=10) as client:
        try:
            resp = await client.post(
                f"https://api.github.com/repos/{settings.github_repo}/issues",
                headers=headers,
                json=payload,
            )
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            logger.error("GitHub Issues API error: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to create support ticket. Please try again.",
            )
        except httpx.RequestError as exc:
            logger.error("GitHub Issues API request error: %s", exc)
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Support service unavailable. Please try again.",
            )

    data = resp.json()
    return SupportTicketResponse(
        issue_number=data["number"],
        issue_url=data["html_url"],
        message="Your support ticket has been submitted.",
    )
