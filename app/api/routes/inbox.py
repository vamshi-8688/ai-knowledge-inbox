from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.models.email import EmailMessage
from app.models.inbox import ReplyApproval
from app.services.inbox_workflow import InboxWorkflow
from app.api.routes.approvals import service as approval_service

router = APIRouter(prefix="/inbox", tags=["Inbox"])


class ProcessEmailRequest(BaseModel):
    message_id: str = Field(min_length=1, max_length=200)
    sender: str = Field(min_length=1, max_length=320)
    subject: str = Field(min_length=1, max_length=500)
    body: str = Field(min_length=1, max_length=20000)


@router.post("/process")
def process_inbox_email(request: ProcessEmailRequest):
    try:
        email = EmailMessage(
            message_id=request.message_id,
            sender=request.sender,
            subject=request.subject,
            body=request.body,
        )

        workflow = InboxWorkflow()
        result = workflow.process_email(email)

        classification = result.get("classification", {})
        if hasattr(classification, "model_dump"):
            classification = classification.model_dump()

        category = classification.get("category", "other")

        approval = ReplyApproval(
            message_id=request.message_id,
            draft=result["draft"],
            category=category,
            requires_human_approval=True,
            sent=False,
        )

        saved_approval = approval_service.create_pending(approval)

        response = dict(result)
        response["approval"] = saved_approval.model_dump()
        response["approval_status"] = "pending"
        response["sent"] = False

        return response

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Inbox processing failed: {str(exc)}",
        ) from exc