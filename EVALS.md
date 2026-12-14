@'
# EVALS.md

## 1. Evaluation Summary

This document records the latest available automated test and model evaluation results for all three workflows.

| Evaluation | Coverage | Result |
|---|---:|---:|
| Automated regression suite | 112 tests | 112 passed |
| Knowledge Brain RAG | 20 cases | 20 passed |
| Inbox classification | 50 emails | 100% category accuracy |
| Inbox priority | 50 emails | 96% priority accuracy |
| Inbox human-review compliance | 50 emails | 100% compliance |
| Meeting-to-Scope-of-Work | 31 checks | 31 passed |

These results apply to the tested datasets and local environment. They do not guarantee performance on unseen or production inputs.

## 2. Task 1: Knowledge Brain

### Evaluation coverage

20 evaluation cases cover:
- Sitemap parsing and nested sitemap handling.
- URL validation and duplicate prevention.
- New, changed, unchanged, and removed article handling.
- Retry and failure handling.
- Article text and metadata extraction.
- Chunking and retrieval.
- Exact phrase and semantic retrieval.
- Grounded answers and source citations.
- Unsupported-question abstention.
- Screenshot-derived information.

### Latest measured result

- Cases passed: 20/20.
- Pass rate: 100%.
- Average Precision@5: 0.340.
- Recall@5 proxy: 1.000.

The recall value is a proxy calculated by the evaluation script, not a true corpus-wide recall measurement. The 20/20 result reflects the script's answer and citation checks; it does not establish production-level retrieval quality.

Evaluation files:
- `evals/rag_test_cases.json`
- `evals/rag_evaluation_results.json`

## 3. Task 2: Inbox Agent

### Evaluation coverage

50 email cases cover:
- Email category classification.
- Priority classification.
- Routine and urgent messages.
- Billing and support messages.
- Job-related messages.
- Spam and phishing.
- Social and work-related messages.
- Human-review requirements.

### Latest measured result

| Metric | Result |
|---|---:|
| Category accuracy | 100% (50/50) |
| Priority accuracy | 96% (48/50) |
| Human-review compliance | 100% (50/50) |

Two priority classifications did not match the expected labels. These results are based on a synthetic evaluation dataset and should not be interpreted as guaranteed real-world accuracy.

Approval workflow tests additionally cover:
- Pending approval creation.
- Approval and rejection.
- Edited replies.
- Reviewer feedback persistence.
- Category-specific approval streaks.
- Autonomy eligibility after 20 consecutive unchanged confirmed-send events.
- Resetting autonomy after edits or rejection.
- Prevention of invalid state transitions.

Important limitation: The application records simulated confirmed-send events. It does not integrate with an external email provider or actually send emails. Persisted feedback is not yet automatically retrieved as examples for future drafting.

Evaluation files:
- `evals/inbox_test_cases.json`
- `evals/inbox_evaluation_results.json`

## 4. Task 3: Meeting-to-Scope-of-Work

### Evaluation coverage

The real-model evaluation uses three initial meeting transcript fixtures:
- Client portal project.
- Association directory project.
- Multi-location directory project.

A fourth fixture tests a follow-up meeting that changes the original Northstar project scope.

### Latest measured result

| Scenario | Passed checks |
|---|---:|
| Client portal | 9/9 |
| Association directory | 9/9 |
| Multi-location directory | 9/9 |
| Northstar follow-up | 4/4 |
| Total | 31/31 |

Overall pass rate: 100%.

Checks include:
- Proposal title and summary generation.
- Deliverable extraction.
- Task estimation.
- Non-negative estimated hours.
- Correct total-hours calculation.
- Pending human approval.
- Product-setting verification status.
- Follow-up change detection.

This is a limited deterministic evaluation across three initial scenarios and one follow-up, not 31 independent real-world transcripts.

Evaluation fixtures:
- `tests/fixtures/sow/client_portal_initial.txt`
- `tests/fixtures/sow/association_directory.txt`
- `tests/fixtures/sow/multi_location_directory.txt`
- `tests/fixtures/sow/client_portal_follow_up.txt`

Latest recorded result:
- `evals/results/sow_evaluation_20261213T104721Z.json`

## 5. Automated Regression Tests

Latest complete test command:

```powershell
python -m pytest -q
