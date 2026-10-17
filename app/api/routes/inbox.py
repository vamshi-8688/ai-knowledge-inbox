
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.models.email import EmailMessage
from app.services.inbox_workflow import InboxWorkflow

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
        return result

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        # Log the exception server-side in a production deployment.
        raise HTTPException(
            status_code=500,
            detail="Inbox processing failed. Check server logs.",
        ) from exc
