
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.vector_store import VectorStore

router = APIRouter(prefix="/search", tags=["Search"])


class SearchRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    top_k: int = Field(default=4, ge=1, le=10)


@router.post("/")
def search_documents(request: SearchRequest):
    try:
        store = VectorStore()
        results = store.search(
            query=request.question.strip(),
            top_k=request.top_k,
        )

        return {
            "question": request.question,
            "result_count": len(results),
            "results": results,
        }

    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Document search failed. Check server logs.",
        ) from exc
