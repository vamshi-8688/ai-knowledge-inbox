
import hashlib
from pathlib import Path
from uuid import uuid4

from app.core.config import settings
from app.services.document_loader import load_document
from app.services.text_processor import chunk_pages
from app.services.vector_store import VectorStore


class IndexingService:
    def __init__(self, vector_store: VectorStore | None = None):
        self.vector_store = vector_store or VectorStore()

    def _calculate_file_hash(self, file_path: str | Path) -> str:
        """Calculate a SHA-256 hash of the file contents."""
        sha256 = hashlib.sha256()

        with open(file_path, "rb") as file:
            for block in iter(lambda: file.read(8192), b""):
                sha256.update(block)

        return sha256.hexdigest()

    def index_file(
        self,
        file_path: str | Path,
        original_filename: str | None = None,
    ) -> dict:
        file_path = Path(file_path).resolve()

        # 1. Load and validate the document.
        document = load_document(
            file_path,
            max_file_size_mb=settings.max_file_size_mb,
        )

        display_filename = original_filename or document["filename"]

        # 2. Calculate the content hash.
        file_hash = self._calculate_file_hash(file_path)

        
        # 3. Check for duplicate content when supported by the store.
        if hasattr(self.vector_store, "list_documents") and hasattr(
            self.vector_store, "get_document"
        ):
            for existing in self.vector_store.list_documents():
                existing_id = existing.get("document_id")

                if not existing_id:
                    continue

                details = self.vector_store.get_document(existing_id)

                if not details:
                    continue

                existing_path = details.get("file_path")

                if not existing_path or not Path(existing_path).is_file():
                    continue

                if self._calculate_file_hash(existing_path) == file_hash:
                    return {
                        "document_id": existing_id,
                        "filename": details.get("filename", display_filename),
                        "file_type": document["file_type"],
                        "character_count": document["character_count"],
                        "chunk_count": details.get("chunk_count", 0),
                        "status": "already_indexed",
                    }

        # 4. Split page-specific text into chunks.
        chunks = chunk_pages(
            document["pages"],
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )

        if not chunks:
            raise ValueError("No text chunks were generated.")

        # 5. Assign a unique document ID.
        document_id = str(uuid4())

        chunk_texts = [chunk["text"] for chunk in chunks]
        page_numbers = [chunk["page"] for chunk in chunks]

        # 6. Store chunks and metadata.
        stored_count = self.vector_store.add_document(
            document_id=document_id,
            filename=display_filename,
            chunks=chunk_texts,
            pages=page_numbers,
            file_path=str(file_path),
        )

        return {
            "document_id": document_id,
            "filename": display_filename,
            "file_type": document["file_type"],
            "character_count": document["character_count"],
            "chunk_count": stored_count,
            "status": "indexed",
        }
