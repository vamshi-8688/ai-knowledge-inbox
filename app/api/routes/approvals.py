from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.models.inbox import ApprovalDecision, ReplyApproval, EmailCategory
from app.services.approval_service import ApprovalService

router = APIRouter(prefix="/approvals", tags=["Approvals"])
service = ApprovalService()


class CreateApprovalRequest(BaseModel):
    message_id: str = Field(min_length=1, max_length=200)
    draft: str = Field(min_length=1, max_length=20000)
    category: EmailCategory = "other"


@router.post("/")
def create_approval(request: CreateApprovalRequest):
    reply = ReplyApproval(
        message_id=request.message_id,
        draft=request.draft,
        category=request.category,
    )

    try:
        return service.create_pending(reply)
    except Exception as exc:
        raise HTTPException(
            status_code=409,
            detail="Could not create approval. The message ID may already exist.",
        ) from exc


@router.get("/autonomy")
def get_autonomy_status():
    return {"categories": service.get_autonomy()}


@router.get("/{message_id}")
def get_approval(message_id: str):
    reply = service.get_reply(message_id)

    if reply is None:
        raise HTTPException(status_code=404, detail="Reply not found.")

    return reply


@router.post("/{message_id}/review")
def review_approval(message_id: str, decision: ApprovalDecision):
    try:
        return service.review(message_id, decision)
    except ValueError as exc:
        status_code = 404 if str(exc) == "Reply not found." else 409
        raise HTTPException(
            status_code=status_code,
            detail=str(exc),
        ) from exc


@router.post("/{message_id}/sent")
def mark_approval_as_sent(message_id: str):
    try:
        return service.mark_sent(message_id)
    except ValueError as exc:
        status_code = 404 if str(exc) == "Reply not found." else 409
        raise HTTPException(
            status_code=status_code,
            detail=str(exc),
        ) from exc
