
from pathlib import Path
import re

import chromadb
from rank_bm25 import BM25Okapi

from app.core.config import settings
from app.services.embeddings import EmbeddingService


class VectorStore:
    def __init__(
        self,
        persist_directory: str | Path | None = None,
        embedding_service: EmbeddingService | None = None,
    ):
        directory = Path(persist_directory or settings.chroma_dir)
        directory.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(path=str(directory))
        self.collection = self.client.get_or_create_collection(
            name="knowledge_chunks",
            metadata={"hnsw:space": "cosine"},
        )
        self.embedding_service = embedding_service or EmbeddingService()

    @staticmethod
    def _tokenize(text: str) -> list[str]:
        """Tokenize text for BM25 keyword retrieval."""
        return re.findall(r"\b\w+\b", text.casefold())

    @staticmethod
    def _chunk_key(item: dict) -> tuple[str, int]:
        """Identify a chunk within its source document."""
        return item["document_id"], item["chunk_index"]

    @staticmethod
    def _normalize_text(text: str) -> str:
        """Normalize text to identify identical chunks."""
        return " ".join(text.split()).casefold()

    def add_document(
        self,
        document_id: str,
        filename: str,
        chunks: list[str],
        pages: list[int | None] | None = None,
        file_path: str | None = None,
        source_url: str = "",
    ) -> int:
        """Embed and store document chunks with source metadata."""
        if not document_id.strip():
            raise ValueError("document_id cannot be empty")

        if not chunks or any(not chunk.strip() for chunk in chunks):
            raise ValueError("Chunks must be non-empty")

        if pages is None:
            pages = [None] * len(chunks)

        if len(pages) != len(chunks):
            raise ValueError("Each chunk must have one page value")

        # Generate embeddings before replacing the existing document.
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
                "source_url": source_url,
            }
            for index, page in enumerate(pages)
        ]

        # Replace previous chunks only after embedding succeeds.
        self.delete_document(document_id)

        self.collection.add(
            ids=ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        return len(chunks)

    def _get_all_chunks(
        self,
        document_id: str | None = None,
    ) -> list[dict]:
        """Load indexed chunks and metadata for BM25 retrieval."""
        kwargs = {"include": ["documents", "metadatas"]}

        if document_id:
            kwargs["where"] = {"document_id": document_id}

        result = self.collection.get(**kwargs)

        documents = result.get("documents") or []
        metadatas = result.get("metadatas") or []

        chunks = []

        for text, metadata in zip(documents, metadatas):
            chunks.append(
                {
                    "text": text,
                    "document_id": metadata["document_id"],
                    "filename": metadata["filename"],
                    "chunk_index": metadata["chunk_index"],
                    "page": (
                        metadata["page"]
                        if metadata.get("page", -1) != -1
                        else None
                    ),
                    "source_url": metadata.get("source_url", ""),
                }
            )

        return chunks

    def _get_vector_distances(
        self,
        query_embedding: list[float],
        chunks: list[dict],
    ) -> dict[tuple[str, int], float]:
        """Calculate cosine distances for specified chunks."""
        if not chunks:
            return {}

        ids = [
            f"{item['document_id']}:{item['chunk_index']}"
            for item in chunks
        ]

        result = self.collection.get(
            ids=ids,
            include=["embeddings"],
        )

        stored_ids = result.get("ids") or []
        embeddings = result.get("embeddings")

        if embeddings is None:
            raise RuntimeError(
                "ChromaDB did not return stored embeddings."
            )

        distances = {}

        for stored_id, embedding in zip(stored_ids, embeddings):
            if embedding is None:
                continue

            dot_product = sum(
                float(a) * float(b)
                for a, b in zip(query_embedding, embedding)
            )
            norm_a = sum(
                float(a) ** 2 for a in query_embedding
            ) ** 0.5
            norm_b = sum(
                float(b) ** 2 for b in embedding
            ) ** 0.5

            if norm_a == 0 or norm_b == 0:
                distance = 1.0
            else:
                similarity = dot_product / (norm_a * norm_b)
                similarity = max(-1.0, min(1.0, similarity))
                distance = 1.0 - similarity

            document_id, chunk_index = stored_id.rsplit(":", 1)
            distances[(document_id, int(chunk_index))] = distance

        return distances

    def search(
        self,
        query: str,
        top_k: int = 4,
        document_id: str | None = None,
    ) -> list[dict]:
        """Combine semantic and keyword retrieval using RRF."""
        if not query.strip():
            raise ValueError("Query cannot be empty")

        if top_k <= 0:
            raise ValueError("top_k must be positive")

        candidate_limit = min(max(top_k * 3, top_k), 100)

        # 1. Semantic retrieval using ChromaDB.
        query_embedding = self.embedding_service.embed_query(query)

        vector_kwargs = {
            "query_embeddings": [query_embedding],
            "n_results": candidate_limit,
            "include": ["documents", "metadatas", "distances"],
        }

        if document_id:
            vector_kwargs["where"] = {"document_id": document_id}

        vector_result = self.collection.query(**vector_kwargs)

        vector_docs = vector_result.get("documents", [[]])[0] or []
        vector_metas = vector_result.get("metadatas", [[]])[0] or []
        vector_distances = vector_result.get("distances", [[]])[0] or []

        vector_candidates = []

        for text, metadata, distance in zip(
            vector_docs, vector_metas, vector_distances
        ):
            vector_candidates.append(
                {
                    "text": text,
                    "document_id": metadata["document_id"],
                    "filename": metadata["filename"],
                    "chunk_index": metadata["chunk_index"],
                    "page": (
                        metadata["page"]
                        if metadata.get("page", -1) != -1
                        else None
                    ),
                    "source_url": metadata.get("source_url", ""),
                    "distance": float(distance),
                }
            )

        # 2. Keyword retrieval using BM25.
        all_chunks = self._get_all_chunks(document_id)

        if not all_chunks:
            return []

        # Include the document title in BM25 indexing.
        # This helps retrieve articles when users mention
        # settings names or article titles in their questions.
        tokenized_corpus = [
            self._tokenize(
                f"{item['filename']} {item['text']}"
            )
            for item in all_chunks
        ]

        query_tokens = self._tokenize(query)

        if query_tokens and any(tokenized_corpus):
            bm25 = BM25Okapi(tokenized_corpus)
            scores = bm25.get_scores(query_tokens).tolist()
        else:
            scores = [0.0] * len(all_chunks)

        bm25_indices = sorted(
            range(len(all_chunks)),
            key=lambda index: scores[index],
            reverse=True,
        )

        bm25_candidates = [
            all_chunks[index]
            for index in bm25_indices[:candidate_limit]
            if scores[index] > 0
        ]
        
        # Prioritize exact phrases explicitly quoted by the user.
        quoted_phrases = re.findall(r'"([^"]{4,})"', query)

        quoted_phrase_tokens = [
            self._tokenize(phrase)
            for phrase in quoted_phrases
        ]

        exact_phrase_candidates = []

        for item, tokens in zip(all_chunks, tokenized_corpus):
            for phrase_tokens in quoted_phrase_tokens:
                phrase_length = len(phrase_tokens)

                if phrase_length and any(
                    tokens[i:i + phrase_length] == phrase_tokens
                    for i in range(len(tokens) - phrase_length + 1)
                ):
                    exact_phrase_candidates.append(item)
                    break

        bm25_candidates = exact_phrase_candidates + bm25_candidates

        # 3. Remove duplicate chunk IDs within each ranking.
        def deduplicate_ranking(results: list[dict]) -> list[dict]:
            unique = []
            seen = set()

            for item in results:
                key = self._chunk_key(item)

                if key in seen:
                    continue

                seen.add(key)
                unique.append(item)

            return unique

        vector_candidates = deduplicate_ranking(vector_candidates)
        bm25_candidates = deduplicate_ranking(bm25_candidates)

        # 4. Reciprocal Rank Fusion.
        fused_scores: dict[tuple[str, int], float] = {}
        candidate_data: dict[tuple[str, int], dict] = {}

        def add_ranked_results(results: list[dict]) -> None:
            seen = set()

            for item in results:
                key = self._chunk_key(item)

                if key in seen:
                    continue

                seen.add(key)
                rank = len(seen)

                fused_scores[key] = fused_scores.get(key, 0.0) + (
                    1.0 / (60 + rank)
                )

                if key not in candidate_data:
                    candidate_data[key] = item.copy()
                elif item.get("distance") is not None:
                    candidate_data[key].update(item)

        add_ranked_results(vector_candidates)
        add_ranked_results(bm25_candidates)
        
        # Give exact quoted phrase matches priority during fusion.
        for item in exact_phrase_candidates:
            key = self._chunk_key(item)

            if key in fused_scores:
                fused_scores[key] += 1.0

        # 5. Calculate cosine distances for BM25-only candidates.
        missing_distance_chunks = [
            item
            for item in candidate_data.values()
            if item.get("distance") is None
        ]

        measured_distances = self._get_vector_distances(
            query_embedding,
            missing_distance_chunks,
        )

        for key, item in candidate_data.items():
            if item.get("distance") is None:
                item["distance"] = measured_distances.get(key)

        # 6. Rank by RRF, filter by relevance, and deduplicate text.
        ranked_keys = sorted(
            fused_scores,
            key=lambda key: fused_scores[key],
            reverse=True,
        )

        matches = []
        seen_texts = set()
        threshold = settings.relevance_threshold

        for key in ranked_keys:
            item = candidate_data[key]
            distance = item.get("distance")

            if distance is None or distance > threshold:
                continue

            normalized_text = self._normalize_text(item["text"])

            if normalized_text in seen_texts:
                continue

            seen_texts.add(normalized_text)
            matches.append(item)

            if len(matches) >= top_k:
                break

        return matches

    def list_documents(self) -> list[dict]:
        """Return unique documents currently indexed in ChromaDB."""
        result = self.collection.get(include=["metadatas"])
        documents_by_id = {}

        for metadata in result.get("metadatas") or []:
            document_id = metadata["document_id"]

            if document_id not in documents_by_id:
                documents_by_id[document_id] = {
                    "document_id": document_id,
                    "filename": metadata["filename"],
                    "source_url": metadata.get("source_url", ""),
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

        metadatas = result.get("metadatas") or []

        if not metadatas:
            return None

        first = metadatas[0]

        return {
            "document_id": first["document_id"],
            "filename": first["filename"],
            "file_path": first.get("file_path", ""),
            "source_url": first.get("source_url", ""),
            "chunk_count": len(metadatas),
        }

    def delete_document(self, document_id: str) -> None:
        """Delete all indexed chunks belonging to a document."""
        self.collection.delete(
            where={"document_id": document_id}
        )
