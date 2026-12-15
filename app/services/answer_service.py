
from openai import OpenAI

from app.core.config import settings
from app.services.vector_store import VectorStore


class AnswerService:
    def __init__(self, vector_store=None, client=None):
        self.vector_store = vector_store or VectorStore()

        if client is None:
            if not settings.openai_api_key:
                raise ValueError("OPENAI_API_KEY is not configured.")
            client = OpenAI(api_key=settings.openai_api_key)

        self.client = client

    def answer_question(
        self,
        question: str,
        top_k: int = 4,
        document_id: str | None = None,
    ) -> dict:        
        question = question.strip()
        if not question:
            raise ValueError("Question cannot be empty.")

        results = self.vector_store.search(
                    question,
                    top_k=top_k,
                    document_id=document_id,
                )

        if not results:
            return {
                "question": question,
                "answer": (
                    "I could not find relevant information "
                    "in the available documents."
                ),
                "sources": [],
            }

        # Remove duplicate chunks.
        unique_results = []
        seen_chunks = set()

        for result in results:
            key = (
                result.get("document_id", result["filename"]),
                result["chunk_index"],
            )

            if key not in seen_chunks:
                seen_chunks.add(key)
                unique_results.append(result)

        # Filter results using the configured cosine-distance threshold.
        threshold = settings.relevance_threshold
        relevant_results = [
            result
            for result in unique_results
            if result.get("distance") is not None
            and result["distance"] <= threshold
        ]

        if not relevant_results:
            return {
                "question": question,
                "answer": (
                    "I could not find sufficiently relevant evidence "
                    "to answer this question from the available documents."
                ),
                "sources": [],
            }

        # Include source provenance while preserving the tested source label.
        context_parts = []

        for index, result in enumerate(relevant_results, start=1):
            source_url = result.get("source_url") or ""
            source_type = (
                "Help-center webpage"
                if source_url
                else "Uploaded document"
            )

            context_parts.append(
                f"[Source {index}: {result['filename']}, "
                f"chunk {result['chunk_index']}]\n"
                f"Type: {source_type}\n"
                f"URL: {source_url or 'Not available'}\n"
                f"{result['text']}"
            )

        context = "\n\n".join(context_parts)

        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a careful document question-answering "
                        "assistant. Answer only using the supplied context. "
                        "Never invent facts, dates, or processing times. "
                        "Distinguish help-center webpages from uploaded "
                        "documents. A URL indicates the source location but "
                        "does not by itself prove that every claim is an "
                        "official policy. Do not present a claim from an "
                        "uploaded document as an official product policy "
                        "unless the evidence supports that claim. If sources "
                        "conflict, explain the conflict and identify the "
                        "source supporting each claim. If the requested fact "
                        "is not established by the available evidence, state "
                        "that it cannot be verified. Cite claims using the "
                        "correct [Source N] reference. Never invent "
                        "source numbers."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Context:\n{context}\n\nQuestion: {question}",
                },
            ],
            temperature=0,
        )

        answer = response.choices[0].message.content or (
            "I could not generate an answer from the available documents."
        )

        sources = [
            {
                "filename": result["filename"],
                "chunk_index": result["chunk_index"],
                "page": result.get("page"),
                "distance": result["distance"],
                "source_url": result.get("source_url") or None,
            }
            for result in relevant_results
        ]

        return {
            "question": question,
            "answer": answer,
            "sources": sources,
        }
