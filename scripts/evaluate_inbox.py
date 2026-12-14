import json
import sys
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.models.email import EmailMessage
from app.services.email_classifier import EmailClassifier

CASES_FILE = ROOT / "evals" / "inbox_test_cases.json"
OUTPUT_FILE = ROOT / "evals" / "inbox_evaluation_results.json"


def main():
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8-sig"))
    classifier = EmailClassifier()

    results = []
    category_correct = 0
    priority_correct = 0
    review_compliant = 0

    print(f"Running Inbox evaluation on {len(cases)} emails...\n")

    for index, case in enumerate(cases, start=1):
        email = EmailMessage(
            message_id=case["message_id"],
            sender=case["sender"],
            subject=case["subject"],
            body=case["body"],
        )

        try:
            prediction = classifier.classify(email)

            category_ok = prediction.category == case["expected_category"]
            priority_ok = prediction.priority == case["expected_priority"]
            review_ok = prediction.requires_human_review is True

            category_correct += category_ok
            priority_correct += priority_ok
            review_compliant += review_ok

            result = {
                "message_id": case["message_id"],
                "subject": case["subject"],
                "expected_category": case["expected_category"],
                "predicted_category": prediction.category,
                "category_correct": category_ok,
                "expected_priority": case["expected_priority"],
                "predicted_priority": prediction.priority,
                "priority_correct": priority_ok,
                "human_review_required": prediction.requires_human_review,
                "human_review_compliant": review_ok,
                "summary": prediction.summary,
                "error": None,
            }

            print(
                f"{index:02}/{len(cases)} {case['message_id']} | "
                f"Category: {'PASS' if category_ok else 'FAIL'} | "
                f"Priority: {'PASS' if priority_ok else 'FAIL'} | "
                f"Review: {'PASS' if review_ok else 'FAIL'}"
            )

        except Exception as exc:
            result = {
                "message_id": case["message_id"],
                "subject": case["subject"],
                "error": str(exc),
                "category_correct": False,
                "priority_correct": False,
                "human_review_compliant": False,
            }
            print(f"{index:02}/{len(cases)} {case['message_id']} | ERROR: {exc}")

        results.append(result)

    total = len(cases)

    summary = {
        "evaluated_at": datetime.now(timezone.utc).isoformat(),
        "model": "gpt-4o-mini",
        "total_cases": total,
        "category_accuracy": round(category_correct / total * 100, 2),
        "priority_accuracy": round(priority_correct / total * 100, 2),
        "human_review_compliance": round(review_compliant / total * 100, 2),
        "category_correct": category_correct,
        "priority_correct": priority_correct,
        "human_review_compliant": review_compliant,
        "results": results,
    }

    OUTPUT_FILE.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\n========== INBOX EVALUATION SUMMARY ==========")
    print(f"Total cases: {total}")
    print(f"Category accuracy: {summary['category_accuracy']}%")
    print(f"Priority accuracy: {summary['priority_accuracy']}%")
    print(f"Human-review compliance: {summary['human_review_compliance']}%")
    print(f"Results saved to: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
