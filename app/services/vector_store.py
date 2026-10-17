
from pathlib import Path

import chromadb

from app.core.config import settings
from app.services.embeddings import EmbeddingService


class VectorStore:
    def __init__(
        self,
        persist_directory: str | Path | None = None,
        embedding_service: EmbeddingService | None = None,
    ):
        directory = Path(
            persist_directory or settings.chroma_dir
        )
        directory.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(directory)
        )
        self.collection = self.client.get_or_create_collection(
            name="knowledge_chunks",
            metadata={"hnsw:space": "cosine"},
        )
        self.embedding_service = (
            embedding_service or EmbeddingService()
        )

    def add_document(
        self,
        document_id: str,
        filename: str,
        chunks: list[str],
        pages: list[int | None] | None = None,
        file_path: str | None = None,
    ) -> int:
        if not document_id.strip():
            raise ValueError("document_id cannot be empty")

        if not chunks or any(not chunk.strip() for chunk in chunks):
            raise ValueError("Chunks must be non-empty")

        if pages is None:
            pages = [None] * len(chunks)

        if len(pages) != len(chunks):
            raise ValueError("Each chunk must have one page value")
        
        # Generate embeddings first so a failure does not delete
        # the currently indexed version of this document.
        embeddings = self.embedding_service.embed_texts(chunks)
        
        ids = [
            f"{document_id}:{index}"
            for index in range(len(chunks))
        ]

        metadatas = [
            {
                "document_id": document_id,
                "filename": filename,
                "chunk_index": index,
                "page": page if page is not None else -1,
                "file_path": file_path or "",
            }
            for index, page in enumerate(pages)
        ]
        
        self.delete_document(document_id)

        self.collection.add(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        return len(chunks)

    
    def search(
        self,
        query: str,
        top_k: int = 4,
        document_id: str | None = None,
    ) -> list[dict]:
        if not query.strip():
            raise ValueError("Query cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be positive")

        query_embedding = self.embedding_service.embed_query(query)

        # Fetch extra candidates so duplicates do not reduce the final results.
        kwargs = {
            "query_embeddings": [query_embedding],
            "n_results": min(max(top_k * 3, top_k), 100),
            "include": [
                "documents",
                "metadatas",
                "distances",
            ],
        }

        if document_id:
            kwargs["where"] = {"document_id": document_id}

        result = self.collection.query(**kwargs)

        matches = []
        seen_chunks = set()

        documents = result.get("documents", [[]])[0] or []
        metadatas = result.get("metadatas", [[]])[0] or []
        distances = result.get("distances", [[]])[0] or []

        for index, chunk in enumerate(documents):
            metadata = metadatas[index]
            distance = distances[index]

            # Treat the same chunk within the same document as one result.
            chunk_key = (
                metadata.get("document_id"),
                metadata.get("chunk_index"),
            )

            if chunk_key in seen_chunks:
                continue

            seen_chunks.add(chunk_key)

            matches.append(
                {
                    "text": chunk,
                    "document_id": metadata["document_id"],
                    "filename": metadata["filename"],
                    "chunk_index": metadata["chunk_index"],
                    "page": (
                        metadata["page"]
                        if metadata.get("page", -1) != -1
                        else None
                    ),
                    "distance": distance,
                }
            )

            if len(matches) >= top_k:
                break

        return matches

    
    def list_documents(self) -> list[dict]:
        """Return unique documents currently indexed in ChromaDB."""
        result = self.collection.get(
            include=["metadatas"]
        )

        documents_by_id = {}

        for metadata in result["metadatas"]:
            document_id = metadata["document_id"]

            if document_id not in documents_by_id:
                documents_by_id[document_id] = {
                    "document_id": document_id,
                    "filename": metadata["filename"],
                    "chunk_count": 0,
                }

            documents_by_id[document_id]["chunk_count"] += 1

        return list(documents_by_id.values())


    def get_document(self, document_id: str) -> dict | None:
        """Return metadata for one indexed document."""
        result = self.collection.get(
            where={"document_id": document_id},
            include=["metadatas"],
        )

        metadatas = result["metadatas"]

        if not metadatas:
            return None

        first = metadatas[0]

        return {
            "document_id": first["document_id"],
            "filename": first["filename"],
            "file_path": first.get("file_path", ""),
            "chunk_count": len(metadatas),
        }

    def delete_document(self, document_id: str) -> None:
        self.collection.delete(
            where={"document_id": document_id}
        )
