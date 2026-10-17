
import logging
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.config import settings
from app.services.document_loader import DocumentLoadError
from app.services.indexing_service import IndexingService
from app.services.vector_store import VectorStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["Documents"])

ALLOWED_EXTENSIONS = {".pdf", ".txt"}
READ_CHUNK_SIZE = 1024 * 1024  # 1 MB


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    destination = None

    try:
        # Validate the original filename and extension.
        original_name = file.filename or ""
        filename = Path(original_name).name
        extension = Path(filename).suffix.lower()

        if (
            not filename
            or filename in {".", ".."}
            or "\x00" in filename
            or extension not in ALLOWED_EXTENSIONS
        ):
            raise HTTPException(
                status_code=400,
                detail="Only PDF and TXT files are supported.",
            )

        # Read at most the configured limit plus one byte.
        max_bytes = settings.max_file_size_mb * 1024 * 1024
        content = bytearray()

        while True:
            remaining = max_bytes + 1 - len(content)
            if remaining <= 0:
                break

            chunk = await file.read(min(READ_CHUNK_SIZE, remaining))
            if not chunk:
                break

            content.extend(chunk)

            if len(content) > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail="File exceeds the maximum allowed size.",
                )

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Uploaded file is empty.",
            )

        # Store using a server-generated filename.
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        destination = settings.upload_dir / f"{uuid4().hex}{extension}"
        destination.write_bytes(content)

        result = IndexingService().index_file(
            destination,
            original_filename=filename,
        )

        return result

    except HTTPException:
        if destination is not None:
            destination.unlink(missing_ok=True)
        raise

    except DocumentLoadError as exc:
        if destination is not None:
            destination.unlink(missing_ok=True)

        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        logger.exception("Document indexing failed")

        if destination is not None:
            destination.unlink(missing_ok=True)

        raise HTTPException(
            status_code=500,
            detail="Document indexing failed. Check server logs.",
        ) from exc

    finally:
        await file.close()


@router.get("/")
def list_documents():
    """List indexed documents without exposing filesystem paths."""
    try:
        documents = VectorStore().list_documents()

        return [
            {
                "document_id": doc["document_id"],
                "filename": doc["filename"],
                "chunk_count": doc["chunk_count"],
            }
            for doc in documents
        ]

    except Exception as exc:
        logger.exception("Failed to list documents")

        raise HTTPException(
            status_code=500,
            detail="Failed to retrieve documents.",
        ) from exc


@router.delete("/{document_id}")
def delete_document(document_id: str):
    """Delete indexed content and its file, if safely inside upload_dir."""
    try:
        vector_store = VectorStore()
        document = vector_store.get_document(document_id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            )

        upload_dir = settings.upload_dir.resolve()
        stored_path = document.get("file_path")
        file_path = Path(stored_path).resolve() if stored_path else None

        # Delete only files located within the upload directory.
        if file_path is not None and file_path.is_relative_to(upload_dir):
            if file_path.is_file():
                file_path.unlink()

        vector_store.delete_document(document_id)

        return {
            "document_id": document_id,
            "filename": document["filename"],
            "status": "deleted",
        }

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception("Failed to delete document")

        raise HTTPException(
            status_code=500,
            detail="Failed to delete document.",
        ) from exc
