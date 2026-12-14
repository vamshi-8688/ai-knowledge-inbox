
import json
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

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
    """Normalize text for case-insensitive checks."""
    return re.sub(r"\s+", " ", str(text).lower()).strip()


def normalize_source_title(text):
    """Normalize punctuation and spacing in source titles."""
    return " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))


def tokenize(text):
    """Extract alphanumeric words for flexible keyword matching."""
    return re.findall(r"[a-z0-9]+", normalize(text))


def contains_any(text, phrases):
    """Return True when at least one phrase occurs in the text."""
    return any(normalize(phrase) in normalize(text) for phrase in phrases)


def is_relevant(chunk_text, keywords):
    """Check whether a chunk contains all required keyword phrases."""
    chunk_words = set(tokenize(chunk_text))

    if not keywords:
        return False

    for keyword in keywords:
        keyword_words = tokenize(keyword)

        if not keyword_words:
            return False

        if not all(word in chunk_words for word in keyword_words):
            return False

    return True


def calculate_retrieval_metrics(results, keywords):
    """
    Calculate keyword-based Precision@K and a limited Recall@K proxy.

    This recall value is a proxy, not true corpus-wide recall.
    """
    retrieved_count = len(results)

    if not keywords:
        return {
            "precision_at_k": None,
            "recall_at_k_proxy": None,
            "relevant_chunks": 0,
            "retrieved_chunks": retrieved_count,
        }

    relevant_count = sum(
        1
        for result in results
        if is_relevant(result.get("text", ""), keywords)
    )

    precision = (
        relevant_count / retrieved_count
        if retrieved_count
        else 0.0
    )

    # Proxy: assumes at least one relevant evidence chunk is expected.
    recall_proxy = 1.0 if relevant_count > 0 else 0.0

    return {
        "precision_at_k": round(precision, 3),
        "recall_at_k_proxy": round(recall_proxy, 3),
        "relevant_chunks": relevant_count,
        "retrieved_chunks": retrieved_count,
    }


def check_answer(case, answer, sources):
    """
    Check required facts rather than requiring an exact sentence match.

    These checks are tailored to the facts in the current test dataset.
    """
    question_id = case["id"]
    answer_text = normalize(answer)

    # Refund request deadline: original question and paraphrase.
    if question_id in ("rag-001", "rag-006"):
        has_deadline = contains_any(
            answer_text,
            ["30 days", "thirty days"],
        )
        has_purchase_context = contains_any(
            answer_text,
            ["purchase", "bought", "buying", "bought something"],
        )

        return has_deadline and has_purchase_context

    # Refund processing time.
    if question_id == "rag-002":
        has_duration = contains_any(
            answer_text,
            [
                "5-7 business days",
                "5–7 business days",
                "5 to 7 business days",
                "five to seven business days",
            ],
        )

        return has_duration and "refund" in answer_text

    # Digital products: refund restriction, download, and legal exception.
    if question_id == "rag-003":
        refund_terms = [
            "non-refundable",
            "nonrefundable",
            "not refundable",
            "cannot return",
            "can't return",
            "cannot be returned",
            "not eligible for a refund",
            "not eligible for refund",
            "cannot get a refund",
            "cannot be refunded",
        ]

        has_refund_term = contains_any(answer_text, refund_terms)
        has_download = "download" in answer_text
        has_legal_exception = contains_any(
            answer_text,
            [
                "applicable law",
                "required by law",
                "legal requirement",
                "unless the law requires",
            ],
        )

        return (
            has_refund_term
            and has_download
            and has_legal_exception
        )

    # Required proof for a refund.
    if question_id == "rag-004":
        has_order_id = contains_any(
            answer_text,
            ["order id", "order number"],
        )
        has_proof_of_purchase = "proof of purchase" in answer_text

        return has_order_id or has_proof_of_purchase

    # Combined question: proof AND processing time must both be answered.
    if question_id == "rag-008":
        has_order_id = contains_any(
            answer_text,
            ["order id", "order number"],
        )
        has_proof_of_purchase = "proof of purchase" in answer_text

        has_required_proof = has_order_id or has_proof_of_purchase

        has_duration = contains_any(
            answer_text,
            [
                "5-7 business days",
                "5–7 business days",
                "5 to 7 business days",
                "five to seven business days",
            ],
        )

        return has_required_proof and has_duration

    # For future test cases, use their configured required keywords.
    required_keywords = case.get("required_answer_keywords", [])

    if required_keywords:
        return all(
            contains_any(answer_text, [keyword])
            for keyword in required_keywords
        )

    # Unknown supported test cases should not pass automatically.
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
    """Run answer, citation, source, and retrieval checks."""
    question = case["question"]
    expected_behavior = case["expected_behavior"]
    expected_source = case.get("expected_source")
    keywords = case.get("relevant_chunk_keywords", [])

    print(f"\n=== {case['id']}: {question} ===")

    # Run the application's normal RAG answer pipeline.
    response = answer_service.answer_question(question)

    if isinstance(response, dict):
        answer = response.get("answer", "")
        sources = response.get("sources", [])
    else:
        answer = getattr(response, "answer", "")
        sources = getattr(response, "sources", [])

    if not isinstance(answer, str):
        answer = str(answer)

    # Independently retrieve chunks for retrieval evaluation.
    retrieval_results = vector_store.search(
        question,
        top_k=TOP_K,
    )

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
            any(
                normalize_source_title(expected_source)
                == normalize_source_title(name)
                for name in source_names
            )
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
        # Unsupported questions should be answered with an abstention.
        abstention_phrases = [
            "could not find",
            "cannot determine",
            "not enough information",
            "does not provide enough information",
            "don't have enough information",
            "do not have enough information",
            "unable to answer",
            "no relevant information",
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
        print(
            f"Recall@{TOP_K} (proxy): "
            f"{metrics['recall_at_k_proxy']:.3f}"
        )
        print(
            "Relevant retrieved chunks: "
            f"{metrics['relevant_chunks']}/"
            f"{metrics['retrieved_chunks']}"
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
            item["precision_at_k"]
            for item in supported_metrics
        ) / len(supported_metrics)

        recall_proxies = [
            item["recall_at_k_proxy"]
            for item in supported_metrics
            if item["recall_at_k_proxy"] is not None
        ]

        print(f"Average Precision@{TOP_K}: {avg_precision:.3f}")

        if recall_proxies:
            avg_recall_proxy = sum(recall_proxies) / len(recall_proxies)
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
