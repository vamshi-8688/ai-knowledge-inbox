import json
import logging
import time
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.models.sow import (
    FollowUpRequest,
    SOWApprovalRequest,
    SOWRequest,
)
from app.services.sow_workflow import SOWWorkflow

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "sow"
RESULTS = ROOT / "evals" / "results"

SCENARIOS = [
    {
        "name": "customer_portal",
        "client": "Northstar Equipment",
        "file": "client_portal_initial.txt",
    },
    {
        "name": "association_directory",
        "client": "Meridian Professional Association",
        "file": "association_directory.txt",
    },
    {
        "name": "multi_location_directory",
        "client": "Cedar Retail Group",
        "file": "multi_location_directory.txt",
    },
]


def check(condition, description):
    return {
        "check": description,
        "passed": bool(condition),
    }


def evaluate_proposal(record):
    proposal = record.proposal
    tasks = proposal.tasks

    checks = [
        check(bool(proposal.title.strip()), "Proposal has a title"),
        check(bool(proposal.executive_summary.strip()), "Executive summary exists"),
        check(bool(proposal.scope.deliverables), "Scope has deliverables"),
        check(bool(tasks), "At least one task estimate exists"),
        check(
            all(task.estimated_hours >= 0 for task in tasks),
            "Task estimates are non-negative",
        ),
        check(
            abs(
                proposal.total_estimated_hours
                - sum(task.estimated_hours for task in tasks)
            ) < 0.01,
            "Total hours equal the sum of task estimates",
        ),
        check(
            record.approval_status == "pending_approval",
            "Generated proposal requires human approval",
        ),
        check(
            proposal.approval_status == "pending_approval",
            "Proposal itself is pending approval",
        ),
        check(
            all(
                item.status in {"verified", "unverified", "conflicting"}
                for item in proposal.product_settings
            ),
            "Product setting verification statuses are valid",
        ),
    ]

    return checks


def main():
    logging.basicConfig(level=logging.INFO)

    RESULTS.mkdir(parents=True, exist_ok=True)

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    workflow = SOWWorkflow(db_path=ROOT / "data" / f"sow_eval_{run_id}.db")

    output = {
        "run_id": run_id,
        "model": "gpt-4o-mini",
        "started_at": datetime.now(timezone.utc).isoformat(),
        "scenarios": [],
        "follow_up": None,
    }

    generated_records = {}

    for scenario in SCENARIOS:
        print(f"\nEvaluating: {scenario['name']}")

        transcript_path = FIXTURES / scenario["file"]
        if not transcript_path.exists():
            raise FileNotFoundError(transcript_path)

        transcript = transcript_path.read_text(encoding="utf-8-sig")
        project_id = f"{scenario['name']}-{run_id}"

        started = time.perf_counter()

        try:
            record = workflow.generate(
                SOWRequest(
                    project_id=project_id,
                    client_name=scenario["client"],
                    transcript=transcript,
                )
            )

            elapsed = round(time.perf_counter() - started, 2)
            checks = evaluate_proposal(record)

            scenario_result = {
                "scenario": scenario["name"],
                "project_id": project_id,
                "duration_seconds": elapsed,
                "status": record.approval_status,
                "project_goal": record.analysis.project_goal,
                "clarification_questions": record.clarification.questions,
                "deliverables": record.proposal.scope.deliverables,
                "exclusions": record.proposal.scope.exclusions,
                "task_count": len(record.proposal.tasks),
                "estimated_hours": record.proposal.total_estimated_hours,
                "settings_verification": [
                    item.model_dump()
                    for item in record.proposal.product_settings
                ],
                "checks": checks,
                "passed": all(item["passed"] for item in checks),
            }

            generated_records[scenario["name"]] = record
            print(
                f"  Completed in {elapsed}s | "
                f"{sum(item['passed'] for item in checks)}/{len(checks)} checks passed"
            )

        except Exception as exc:
            logging.exception("Scenario failed: %s", scenario["name"])
            scenario_result = {
                "scenario": scenario["name"],
                "project_id": project_id,
                "error": str(exc),
                "passed": False,
                "checks": [],
            }

        output["scenarios"].append(scenario_result)

    # Follow-up evaluation uses the approved Northstar initial proposal.
    original = generated_records.get("customer_portal")

    if original is not None:
        print("\nEvaluating Northstar follow-up transcript...")

        try:
            workflow.review(
                original.project_id,
                SOWApprovalRequest(
                    decision="approve",
                    reviewer="Evaluation Harness",
                    comment="Evaluation-only simulated approval; not client approval.",
                ),
            )

            follow_up_text = (
                FIXTURES / "client_portal_follow_up.txt"
            ).read_text(encoding="utf-8-sig")

            started = time.perf_counter()

            updated = workflow.process_follow_up(
                original.project_id,
                FollowUpRequest(transcript=follow_up_text),
            )

            elapsed = round(time.perf_counter() - started, 2)
            changes = updated.follow_up_changes

            follow_up_checks = [
                check(bool(changes), "Follow-up changes were detected"),
                check(
                    any(
                        item.change_type in {"added", "changed", "out_of_scope"}
                        for item in changes
                    ),
                    "At least one meaningful scope change was identified",
                ),
                check(
                    updated.approval_status == "pending_approval",
                    "Changed proposal requires fresh human approval",
                ),
                check(
                    any(item.requires_estimate_update for item in changes),
                    "At least one change flags possible estimate impact",
                ),
            ]

            output["follow_up"] = {
                "project_id": original.project_id,
                "duration_seconds": elapsed,
                "changes": [item.model_dump() for item in changes],
                "checks": follow_up_checks,
                "passed": all(item["passed"] for item in follow_up_checks),
            }

            print(
                f"  Completed in {elapsed}s | "
                f"{sum(item['passed'] for item in follow_up_checks)}/"
                f"{len(follow_up_checks)} checks passed"
            )

        except Exception as exc:
            logging.exception("Follow-up evaluation failed")
            output["follow_up"] = {
                "error": str(exc),
                "passed": False,
            }

    all_checks = [
        item
        for scenario in output["scenarios"]
        for item in scenario.get("checks", [])
    ]

    if output["follow_up"]:
        all_checks.extend(output["follow_up"].get("checks", []))

    output["summary"] = {
        "scenario_count": len(output["scenarios"]),
        "successful_scenarios": sum(
            1 for item in output["scenarios"] if item.get("passed")
        ),
        "total_checks": len(all_checks),
        "passed_checks": sum(1 for item in all_checks if item["passed"]),
        "failed_checks": sum(1 for item in all_checks if not item["passed"]),
        "pass_rate": round(
            sum(1 for item in all_checks if item["passed"])
            / len(all_checks) * 100,
            2,
        ) if all_checks else 0,
    }

    output["finished_at"] = datetime.now(timezone.utc).isoformat()

    output_path = RESULTS / f"sow_evaluation_{run_id}.json"
    output_path.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nEvaluation summary:")
    print(json.dumps(output["summary"], indent=2))
    print(f"\nDetailed results saved to: {output_path}")


if __name__ == "__main__":
    main()
