
from pathlib import Path
from uuid import uuid4

from app.core.config import settings
from app.services.document_loader import load_document
from app.services.text_processor import chunk_pages
from app.services.vector_store import VectorStore


class IndexingService:
    def __init__(self, vector_store: VectorStore | None = None):
        self.vector_store = vector_store or VectorStore()

    def index_file(
        self,
        file_path: str | Path,
        original_filename: str | None = None,
    ) -> dict:
        # 1. Load and validate the document.
        document = load_document(
            file_path,
            max_file_size_mb=settings.max_file_size_mb,
        )

        # Use the original name for display and source citations.
        display_filename = original_filename or document["filename"]

        # 2. Split page-specific text into chunks.
        chunks = chunk_pages(
            document["pages"],
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )

        if not chunks:
            raise ValueError("No text chunks were generated.")

        # 3. Assign a unique document ID.
        document_id = str(uuid4())

        # 4. Separate chunk text and page metadata.
        chunk_texts = [chunk["text"] for chunk in chunks]
        page_numbers = [chunk["page"] for chunk in chunks]
        
        # 5. Store chunks with filename, page numbers, and original file path.
        stored_count = self.vector_store.add_document(
            document_id=document_id,
            filename=display_filename,
            chunks=chunk_texts,
            pages=page_numbers,
            file_path=str(Path(file_path).resolve()),
        )

        return {
            "document_id": document_id,
            "filename": display_filename,
            "file_type": document["file_type"],
            "character_count": document["character_count"],
            "chunk_count": stored_count,
            "status": "indexed",
        }
