from fastapi import APIRouter, HTTPException

from app.models.sow import (
    FollowUpRequest,
    SOWApprovalRequest,
    SOWRequest,
)
from app.services.sow_workflow import SOWWorkflow

router = APIRouter(prefix="/sow", tags=["Meeting to Scope of Work"])
workflow = SOWWorkflow()


@router.post("/generate")
def generate_sow(request: SOWRequest):
    try:
        record = workflow.generate(request)
        return record.model_dump()
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="SOW generation failed. Check the server logs.",
        ) from exc


@router.get("/{project_id}")
def get_sow(project_id: str):
    record = workflow.get(project_id)
    if record is None:
        raise HTTPException(status_code=404, detail="SOW project not found.")
    return record.model_dump()


@router.post("/{project_id}/approve")
def review_sow(project_id: str, request: SOWApprovalRequest):
    try:
        record = workflow.review(project_id, request)
        return record.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/{project_id}/follow-up")
def process_follow_up(project_id: str, request: FollowUpRequest):
    try:
        record = workflow.process_follow_up(project_id, request)
        return record.model_dump()
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Follow-up processing failed. Check the server logs.",
        ) from exc
