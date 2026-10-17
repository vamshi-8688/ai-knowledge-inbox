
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

    def answer_question(self, question: str, top_k: int = 4) -> dict:
        question = question.strip()
        if not question:
            raise ValueError("Question cannot be empty.")

        results = self.vector_store.search(question, top_k=top_k)

        # Remove duplicate chunks returned by vector search.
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

        results = unique_results
                
        
        # No indexed chunks were found.
        if not results:
            return {
                "question": question,
                "answer": (
                    "I could not find relevant information "
                    "in the uploaded documents."
                ),
                "sources": [],
            }

        # Keep only chunks whose cosine distance passes the threshold.
        threshold = settings.relevance_threshold
        relevant_results = [
            result
            for result in results
            if result["distance"] <= threshold
        ]

        # Do not call the LLM when retrieved evidence is too dissimilar.
        if not relevant_results:
            return {
                "question": question,
                "answer": (
                    "I could not find sufficiently relevant evidence "
                    "to answer this question from the uploaded documents."
                ),
                "sources": [],
            }

        context_parts = []
        for index, result in enumerate(relevant_results, start=1):
            context_parts.append(
                f"[Source {index}: {result['filename']}, "
                f"chunk {result['chunk_index']}]\n{result['text']}"
            )

        context = "\n\n".join(context_parts)

        response = self.client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a document question-answering assistant. "
                        "Answer using only the supplied context. "
                        "Do not invent facts. If the context does not contain "
                        "enough evidence, clearly say you cannot determine "
                        "the answer from the available documents. "
                        "Cite supporting sources using [Source 1], [Source 2], "
                        "and so on."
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
            }
            for result in relevant_results
        ]

        return {
            "question": question,
            "answer": answer,
            "sources": sources,
        }
