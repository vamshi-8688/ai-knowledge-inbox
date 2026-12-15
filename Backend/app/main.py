
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from fastapi import FastAPI, Depends
from app.core.security import require_api_key

from app.api.routes.approvals import router as approvals_router
from app.api.routes.documents import router as documents_router
from app.api.routes.search import router as search_router
from app.api.routes.answers import router as answers_router
from app.api.routes.inbox import router as inbox_router
from app.api.routes.sow import router as sow_router
from app.core.config import settings


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s", settings.app_name)
    yield
    logger.info("Shutting down %s", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
)


app.include_router(
    documents_router,
    dependencies=[Depends(require_api_key)],
)
app.include_router(
    search_router,
    dependencies=[Depends(require_api_key)],
)
app.include_router(
    answers_router,
    dependencies=[Depends(require_api_key)],
)
app.include_router(
    approvals_router,
    dependencies=[Depends(require_api_key)],
)
app.include_router(
    inbox_router,
    dependencies=[Depends(require_api_key)],
)

app.include_router(
    sow_router,
    dependencies=[Depends(require_api_key)],
)


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.exception_handler(Exception)
async def unexpected_exception_handler(
    request: Request,
    exc: Exception,
):
    logger.error(
        "Unhandled exception on %s %s",
        request.method,
        request.url.path,
        exc_info=(type(exc), exc, exc.__traceback__),
    )

    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
    )
