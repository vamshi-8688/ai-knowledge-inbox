from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.answer_service import AnswerService

router = APIRouter(prefix="/answers", tags=["Answers"])


class AnswerRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=4, ge=1, le=10)
    document_id: str | None = None


@router.post("/")
def answer_question(request: AnswerRequest):
    try:
        service = AnswerService()
        return service.answer_question(
            question=request.question,
            top_k=request.top_k,
            document_id=request.document_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Answer generation failed. Check server logs.",
        )