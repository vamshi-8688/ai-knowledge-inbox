
import re

from rank_bm25 import BM25Okapi

from app.core.config import settings
from app.services.vector_store import VectorStore


QUESTION = "How long does it take to process an approved refund?"
TOP_K = 4
CANDIDATES = min(max(TOP_K * 3, TOP_K), 100)


def tokenize(text: str) -> list[str]:
    """Convert text into lowercase word tokens."""
    return re.findall(r"\b\w+\b", text.casefold())


store = VectorStore()
threshold = settings.relevance_threshold


# 1. Get vector-search rankings directly from ChromaDB.
query_embedding = store.embedding_service.embed_query(QUESTION)

vector_result = store.collection.query(
    query_embeddings=[query_embedding],
    n_results=CANDIDATES,
    include=["documents", "metadatas", "distances"],
)

vector_docs = vector_result["documents"][0] or []
vector_metas = vector_result["metadatas"][0] or []
vector_distances = vector_result["distances"][0] or []

vector_ranked = []

for text, metadata, distance in zip(
    vector_docs, vector_metas, vector_distances
):
    vector_ranked.append({
        "text": text,
        "document_id": metadata["document_id"],
        "filename": metadata["filename"],
        "chunk_index": metadata["chunk_index"],
        "distance": float(distance),
    })


# 2. Get BM25 keyword-search rankings.
all_chunks = store._get_all_chunks()

corpus = [tokenize(item["text"]) for item in all_chunks]
query_tokens = tokenize(QUESTION)

bm25_ranked = []

if corpus and query_tokens and any(corpus):
    bm25 = BM25Okapi(corpus)
    scores = bm25.get_scores(query_tokens)

    indices = sorted(
        range(len(all_chunks)),
        key=lambda i: scores[i],
        reverse=True,
    )

    for index in indices[:CANDIDATES]:
        item = all_chunks[index].copy()
        item["bm25_score"] = float(scores[index])
        bm25_ranked.append(item)


# 3. Combine vector and BM25 rankings using RRF.
fused_scores = {}
candidate_data = {}

for ranking in (vector_ranked, bm25_ranked):
    seen_in_ranking = set()

    for rank, item in enumerate(ranking, start=1):
        key = (item["document_id"], item["chunk_index"])

        # Count a chunk only once per ranking.
        if key in seen_in_ranking:
            continue

        seen_in_ranking.add(key)

        fused_scores[key] = (
            fused_scores.get(key, 0.0) + 1 / (60 + rank)
        )

        if key not in candidate_data:
            candidate_data[key] = item.copy()
        elif item.get("distance") is not None:
            # Preserve the actual cosine distance when available.
            candidate_data[key]["distance"] = item["distance"]


hybrid_ranked = sorted(
    fused_scores,
    key=lambda key: fused_scores[key],
    reverse=True,
)


# 4. Display raw vector-search results.
print(f"Question: {QUESTION}")
print(f"Relevance threshold: {threshold}")

print("\n=== VECTOR SEARCH TOP 4 ===")

for rank, item in enumerate(vector_ranked[:TOP_K], start=1):
    print(
        f"{rank}. distance={item['distance']:.4f} | "
        f"{item['filename']} | "
        f"chunk={item['chunk_index']}"
    )


# 5. Display raw BM25 results.
print("\n=== BM25 SEARCH TOP 4 ===")

for rank, item in enumerate(bm25_ranked[:TOP_K], start=1):
    print(
        f"{rank}. score={item['bm25_score']:.4f} | "
        f"{item['filename']} | "
        f"chunk={item['chunk_index']}"
    )


# 6. Apply the relevance threshold to hybrid results.
filtered_hybrid = []

for key in hybrid_ranked:
    item = candidate_data[key]
    distance = item.get("distance")

    # Reject missing distances and weak semantic matches.
    if distance is None or distance > threshold:
        continue

    filtered_hybrid.append(key)

    if len(filtered_hybrid) >= TOP_K:
        break


# 7. Display filtered hybrid results.
print("\n=== FILTERED HYBRID SEARCH TOP 4 ===")

if not filtered_hybrid:
    print("No results passed the relevance threshold.")

for rank, key in enumerate(filtered_hybrid, start=1):
    item = candidate_data[key]

    print(
        f"{rank}. RRF={fused_scores[key]:.5f} | "
        f"distance={item['distance']:.4f} | "
        f"{item['filename']} | "
        f"chunk={item['chunk_index']}"
    )


# 8. Compare with the actual application search method.
print("\n=== ACTUAL APPLICATION SEARCH CHECK ===")

results = store.search(QUESTION, top_k=TOP_K)

accepted = [
    item
    for item in results
    if item.get("distance") is not None
    and item["distance"] <= threshold
]

print(f"Results returned by store.search(): {len(results)}")
print(f"Results passing threshold: {len(accepted)}")

for rank, item in enumerate(results, start=1):
    print(
        f"{rank}. distance={item['distance']:.4f} | "
        f"{item['filename']} | "
        f"chunk={item['chunk_index']}"
    )
