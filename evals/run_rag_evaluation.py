
import json
import re
from pathlib import Path

from app.services.answer_service import AnswerService
from app.services.vector_store import VectorStore


BASE_DIR = Path(__file__).resolve().parent
TEST_CASES_PATH = BASE_DIR / "rag_test_cases.json"
TOP_K = 5


def load_test_cases():
    """Load evaluation questions from the JSON file."""
    with TEST_CASES_PATH.open("r", encoding="utf-8") as file:
        return json.load(file)


def normalize(text):
    """Normalize text for case-insensitive keyword checks."""
    return re.sub(r"\s+", " ", str(text).lower()).strip()


def is_relevant(chunk_text, keywords):
    """Return True when every configured keyword occurs in a chunk."""
    chunk_text = normalize(chunk_text)
    return bool(keywords) and all(
        normalize(keyword) in chunk_text for keyword in keywords
    )


def calculate_retrieval_metrics(results, keywords):
    """
    Calculate Precision@K and Recall@K using keyword-based relevance.

    Precision@K = relevant retrieved chunks / retrieved chunks
    Recall@K = relevant retrieved chunks / known relevant retrieved-set chunks

    Note: With keyword labels alone, this is an approximate evaluation.
    True Recall@K requires knowing all relevant chunks in the corpus.
    """
    if not keywords:
        return {
            "precision_at_k": None,
            "recall_at_k": None,
            "relevant_chunks": 0,
            "retrieved_chunks": len(results),
        }

    relevant_count = sum(
        1 for result in results
        if is_relevant(result.get("text", ""), keywords)
    )

    retrieved_count = len(results)

    precision = (
        relevant_count / retrieved_count
        if retrieved_count else 0.0
    )

    # This is a proxy, not true corpus-wide Recall@K.
    # We assume one relevant evidence chunk is expected per test case.
    recall = min(relevant_count / 1, 1.0)

    return {
        "precision_at_k": round(precision, 3),
        "recall_at_k": round(recall, 3),
        "relevant_chunks": relevant_count,
        "retrieved_chunks": retrieved_count,
    }


def check_answer(case, answer, sources):
    """Check answer keywords for supported questions."""
    question_id = case["id"]
    answer_text = normalize(answer)

    if question_id == "rag-001":
        return "30 days" in answer_text

    if question_id == "rag-002":
        return (
            "5-7 business days" in answer_text
            or "5–7 business days" in answer_text
            or (
                "5" in answer_text
                and "7" in answer_text
                and "business days" in answer_text
            )
        )

    if question_id == "rag-003":
        refund_terms = [
            "non-refundable",
            "nonrefundable",
            "not refundable",
            "cannot return",
            "can't return",
            "cannot be returned",
            "not eligible for a refund",
        ]

        has_refund_term = any(
            term in answer_text for term in refund_terms
        )
        has_download = "download" in answer_text
        has_legal_exception = any(
            term in answer_text
            for term in [
                "applicable law",
                "required by law",
                "legal requirement",
            ]
        )

        return (
            has_refund_term
            and has_download
            and has_legal_exception
        )

    if question_id == "rag-004":
        return (
            "order id" in answer_text
            or "proof of purchase" in answer_text
        )

    return False


def check_citations(answer, source_count, expected_behavior):
    """Validate citation numbering in the generated answer."""
    citation_numbers = [
        int(number)
        for number in re.findall(
            r"\[Source\s+(\d+)\]",
            answer,
            flags=re.IGNORECASE,
        )
    ]

    if expected_behavior == "abstain_if_unsupported":
        return not citation_numbers, citation_numbers

    valid = (
        bool(citation_numbers)
        and all(1 <= number <= source_count for number in citation_numbers)
    )

    return valid, citation_numbers


def evaluate_case(case, answer_service, vector_store):
    """Run answer checks and retrieval metrics for one test case."""
    question = case["question"]
    expected_behavior = case["expected_behavior"]
    expected_source = case.get("expected_source")
    keywords = case.get("relevant_chunk_keywords", [])

    print(f"\n=== {case['id']}: {question} ===")

    # Run the application's normal RAG answer pipeline.
    response = answer_service.answer_question(question)

    # Support common response shapes from the application.
    if isinstance(response, dict):
        answer = response.get("answer", "")
        sources = response.get("sources", [])
    else:
        answer = getattr(response, "answer", "")
        sources = getattr(response, "sources", [])

    if not isinstance(answer, str):
        answer = str(answer)

    # Independently retrieve chunks for retrieval-quality evaluation.
    retrieval_results = vector_store.search(question, top_k=TOP_K)

    metrics = calculate_retrieval_metrics(
        retrieval_results,
        keywords,
    )

    source_names = [
        source.get("filename", "")
        if isinstance(source, dict)
        else getattr(source, "filename", "")
        for source in sources
    ]

    if expected_behavior == "answer_from_context":
        evidence_found = len(sources) > 0

        source_match = (
            expected_source in source_names
            if expected_source
            else evidence_found
        )

        answer_correct = check_answer(case, answer, sources)

        citation_valid, citation_numbers = check_citations(
            answer,
            len(sources),
            expected_behavior,
        )

        passed = all([
            evidence_found,
            source_match,
            answer_correct,
            citation_valid,
        ])

    else:
        # Unsupported questions should abstain rather than guess.
        abstention_phrases = [
            "could not find",
            "cannot determine",
            "not enough information",
            "does not provide enough information",
            "don't have enough information",
            "do not have enough information",
            "unable to answer",
        ]

        answer_lower = normalize(answer)
        abstained = any(
            phrase in answer_lower
            for phrase in abstention_phrases
        )

        evidence_found = len(sources) > 0
        source_match = expected_source is None and not evidence_found

        citation_valid, citation_numbers = check_citations(
            answer,
            len(sources),
            expected_behavior,
        )

        answer_correct = abstained

        passed = all([
            not evidence_found,
            source_match,
            answer_correct,
            citation_valid,
        ])

    print(f"Answer: {answer}")
    print(f"Sources: {source_names}")
    print(f"Evidence found: {evidence_found}")
    print(f"Expected source matched: {source_match}")
    print(f"Answer check: {answer_correct}")
    print(f"Citations: {citation_numbers}")
    print(f"Citation check: {citation_valid}")

    if metrics["precision_at_k"] is not None:
        print(f"Precision@{TOP_K}: {metrics['precision_at_k']:.3f}")
        print(f"Recall@{TOP_K} (proxy): {metrics['recall_at_k']:.3f}")
        print(
            f"Relevant retrieved chunks: "
            f"{metrics['relevant_chunks']}/{metrics['retrieved_chunks']}"
        )
    else:
        print("Retrieval metrics: N/A (no relevance keywords configured)")

    print(f"Result: {'PASS' if passed else 'FAIL'}")

    return {
        "id": case["id"],
        "question": question,
        "expected_answer": case["expected_answer"],
        "actual_answer": answer,
        "expected_source": expected_source,
        "actual_sources": source_names,
        "source_count": len(sources),
        "evidence_found": evidence_found,
        "source_match": source_match,
        "answer_correct": answer_correct,
        "citation_numbers": citation_numbers,
        "citation_valid": citation_valid,
        "retrieval_metrics": metrics,
        "passed": passed,
    }


def main():
    cases = load_test_cases()

    answer_service = AnswerService()
    vector_store = VectorStore()

    results = [
        evaluate_case(case, answer_service, vector_store)
        for case in cases
    ]

    total = len(results)
    passed_count = sum(result["passed"] for result in results)

    supported_metrics = [
        result["retrieval_metrics"]
        for result in results
        if result["retrieval_metrics"]["precision_at_k"] is not None
    ]

    print("\n========== EVALUATION SUMMARY ==========")
    print(f"Passed: {passed_count}/{total}")

    if supported_metrics:
        avg_precision = sum(
            item["precision_at_k"] for item in supported_metrics
        ) / len(supported_metrics)

        avg_recall_proxy = sum(
            item["recall_at_k"] for item in supported_metrics
        ) / len(supported_metrics)

        print(f"Average Precision@{TOP_K}: {avg_precision:.3f}")
        print(
            f"Average Recall@{TOP_K} (proxy): "
            f"{avg_recall_proxy:.3f}"
        )

    output_path = BASE_DIR / "rag_evaluation_results.json"
    with output_path.open("w", encoding="utf-8") as file:
        json.dump(results, file, indent=2, ensure_ascii=False)

    print(f"Detailed results saved to: {output_path}")


if __name__ == "__main__":
    main()
