
from app.services.vector_store import VectorStore

store = VectorStore()

print("\n=== Indexed documents ===")
for document in store.list_documents():
    print(document)

questions = [
    "How many days do customers have to request a refund?",
    "How long does it take to process an approved refund?",
    "What proof is required to request a refund?",
]

for question in questions:
    print(f"\n=== Question: {question} ===")

    results = store.search(question, top_k=5)

    if not results:
        print("No chunks returned by ChromaDB.")
        continue

    for result in results:
        print(
            f"\nDistance: {result['distance']:.4f}"
            f" | Threshold: {__import__('app.core.config', fromlist=['settings']).settings.relevance_threshold}"
        )
        print(f"File: {result['filename']}")
        print(f"Chunk: {result['chunk_index']}")
        print(f"Text: {result['text'][:500]}")
