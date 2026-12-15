import json
import logging
from typing import TypeVar

from openai import OpenAI
from pydantic import BaseModel

from app.core.config import settings
from app.models.sow import (
    ChangeItem,
    ClarificationResult,
    ProposalDraft,
    ScopeResult,
    SettingVerification,
    TaskEstimate,
    TranscriptAnalysis,
)
from app.services.answer_service import AnswerService

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class BaseSOWAgent:
    """Base class for specialized SOW agents."""

    def __init__(self, client=None, model: str = "gpt-4o-mini"):
        if client is None:
            if not settings.openai_api_key:
                raise ValueError("OPENAI_API_KEY is not configured.")
            client = OpenAI(api_key=settings.openai_api_key)

        self.client = client
        self.model = model

    def generate_json(self, role: str, instructions: str, data: dict) -> dict:
        response = self.client.chat.completions.create(
            model=self.model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are the {role} in a professional AI "
                        "technology consulting workflow. "
                        "Return valid JSON only. Follow the requested "
                        "schema exactly. Do not invent client facts. "
                        "Clearly identify assumptions and uncertainty."
                        f"\n\nTask instructions:\n{instructions}"
                    ),
                },
                {
                    "role": "user",
                    "content": json.dumps(data, ensure_ascii=False, default=str),
                },
            ],
        )

        content = response.choices[0].message.content
        if not content:
            raise ValueError(f"{role} returned an empty response.")

        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            logger.exception("%s returned invalid JSON", role)
            raise ValueError(f"{role} returned invalid JSON.") from exc

        if not isinstance(result, dict):
            raise ValueError(f"{role} must return a JSON object.")

        return result

    def generate_model(
        self,
        role: str,
        instructions: str,
        data: dict,
        output_model: type[T],
    ) -> T:
        result = self.generate_json(role, instructions, data)
        return output_model.model_validate(result)


class TranscriptAnalystAgent(BaseSOWAgent):
    def analyze(self, transcript: str) -> TranscriptAnalysis:
        return self.generate_model(
            "Transcript Analyst Agent",
            """
            Analyze the client meeting transcript.
            Extract the project goal, explicit requirements, constraints,
            assumptions, risks, missing information, and product settings
            that need verification.

            Do not convert assumptions into confirmed requirements.
            Do not invent names, prices, dates, integrations, or commitments.

            Return JSON with:
            project_goal, requirements, constraints, assumptions, risks,
            missing_information, product_settings_to_verify.
            """,
            {"transcript": transcript},
            TranscriptAnalysis,
        )


class ClarificationAgent(BaseSOWAgent):
    def identify_questions(
        self,
        analysis: TranscriptAnalysis,
    ) -> ClarificationResult:
        result = self.generate_json(
            "Clarification Agent",
            """
            Identify the most important unanswered questions that could
            materially affect scope, cost, delivery, or acceptance.

            Do not ask questions already answered in the analysis.
            Prioritize questions that block reliable estimation.
            Set ready_for_scoping to true only when the available information
            is sufficient for a provisional scope. Unresolved questions may
            still be listed.

            Return JSON with:
            {
                "questions": ["Question 1", "Question 2"],
                "ready_for_scoping": true
            }

            IMPORTANT: questions MUST be an array of plain strings.
            Do not return objects inside the questions array.
            """,
            {"analysis": analysis.model_dump()},
        )

        raw_questions = result.get("questions", [])
        if not isinstance(raw_questions, list):
            raise ValueError("Clarification Agent must return a questions list.")

        questions = []
        for item in raw_questions:
            if isinstance(item, str) and item.strip():
                questions.append(item.strip())
            elif isinstance(item, dict):
                question = item.get("question")
                if isinstance(question, str) and question.strip():
                    questions.append(question.strip())

        normalized = {
            "questions": questions,
            "ready_for_scoping": result.get("ready_for_scoping", False),
        }

        return ClarificationResult.model_validate(normalized)


class ScopeBuilderAgent(BaseSOWAgent):
    @staticmethod
    def _to_text(value) -> str:
        """Convert structured LLM output into readable text without losing details."""
        if isinstance(value, str):
            return value.strip()
        if isinstance(value, dict):
            parts = []
            for key, item in value.items():
                text = ScopeBuilderAgent._to_text(item)
                if text:
                    parts.append(f"{key.replace('_', ' ').title()}: {text}")
            return "; ".join(parts)
        if isinstance(value, list):
            return "; ".join(
                ScopeBuilderAgent._to_text(item)
                for item in value
                if item is not None
            )
        if value is None:
            return ""
        return str(value)

    def build_scope(
        self,
        analysis: TranscriptAnalysis,
        clarification: ClarificationResult,
    ) -> ScopeResult:
        result = self.generate_json(
            "Scope Builder Agent",
            """
            Convert the analysis into a clear, bounded statement of work.
            Include title, summary, deliverables, exclusions, milestones,
            and acceptance criteria.

            Keep exclusions explicit. Do not promise dates or functionality
            that the transcript does not support. Treat uncertain items as
            assumptions or unresolved questions, not confirmed deliverables.

            IMPORTANT: deliverables, exclusions, milestones, and
            acceptance_criteria MUST each be arrays of plain strings.
            Do not return nested objects in these arrays.
            """,
            {
                "analysis": analysis.model_dump(),
                "clarification": clarification.model_dump(),
            },
        )

        for field in (
            "deliverables",
            "exclusions",
            "milestones",
            "acceptance_criteria",
        ):
            values = result.get(field, [])
            if not isinstance(values, list):
                raise ValueError(
                    f"Scope Builder Agent returned invalid {field}; expected a list."
                )
            result[field] = [
                self._to_text(item)
                for item in values
                if item is not None and self._to_text(item)
            ]

        return ScopeResult.model_validate(result)


class TaskEstimatorAgent(BaseSOWAgent):
    def estimate_tasks(
        self,
        analysis: TranscriptAnalysis,
        scope: ScopeResult,
    ) -> list[TaskEstimate]:
        result = self.generate_json(
            "Task Estimation Agent",
            """
            Break the proposed scope into actionable implementation tasks.
            Estimate engineering effort in hours, not calendar duration.

            Include task, description, role, estimated_hours, confidence,
            and rationale for each task.

            Estimates must be plausible and traceable to the stated scope.
            Do not hide uncertainty. Return JSON with a tasks array.
            """,
            {
                "analysis": analysis.model_dump(),
                "scope": scope.model_dump(),
            },
        )

        tasks = result.get("tasks")
        if not isinstance(tasks, list):
            raise ValueError("Task Estimator Agent did not return a tasks list.")

        normalized_tasks = []
        for item in tasks:
            if not isinstance(item, dict):
                raise ValueError("Each estimated task must be a JSON object.")

            normalized = dict(item)
            confidence = normalized.get("confidence", "medium")
            if isinstance(confidence, str):
                normalized["confidence"] = confidence.strip().lower()

            normalized_tasks.append(TaskEstimate.model_validate(normalized))

        return normalized_tasks


class SettingsVerificationAgent:
    """Checks product settings against the existing Knowledge Brain."""

    def __init__(self, answer_service=None):
        self.answer_service = answer_service

    def _get_answer_service(self):
        if self.answer_service is None:
            self.answer_service = AnswerService()
        return self.answer_service

    def verify(self, settings_to_check: list[str]) -> list[SettingVerification]:
        verifications = []

        for setting in settings_to_check:
            try:
                result = self._get_answer_service().answer_question(
                    question=(
                        "For this client project, verify the following "
                        "product setting or capability using the indexed "
                        "knowledge sources. State only what the sources "
                        "support. If it is not documented, say so clearly. "
                        f"Setting to verify: {setting}"
                    ),
                    top_k=4,
                )

                answer = result.get("answer", "")
                sources = result.get("sources", [])

                lowered = answer.casefold()
                conflict_terms = ("conflict", "contradict", "inconsistent")
                abstention_terms = (
                    "could not find",
                    "cannot be verified",
                    "cannot verify",
                    "not established",
                    "insufficient evidence",
                    "not documented",
                )

                if any(term in lowered for term in conflict_terms):
                    status = "conflicting"
                elif not sources or any(
                    term in lowered for term in abstention_terms
                ):
                    status = "unverified"
                else:
                    status = "verified"

                verifications.append(
                    SettingVerification(
                        setting=setting,
                        status=status,
                        answer=answer,
                        sources=sources,
                    )
                )

            except Exception:
                logger.exception("Could not verify product setting: %s", setting)
                verifications.append(
                    SettingVerification(
                        setting=setting,
                        status="unverified",
                        answer=(
                            "Verification could not be completed. "
                            "Manual confirmation is required."
                        ),
                        sources=[],
                    )
                )

        return verifications


class ProposalGeneratorAgent(BaseSOWAgent):
    def generate_proposal(
        self,
        client_name: str,
        scope: ScopeResult,
        tasks: list[TaskEstimate],
        analysis: TranscriptAnalysis,
        clarification: ClarificationResult,
        settings_verifications: list[SettingVerification],
    ) -> ProposalDraft:
        total_hours = round(
            sum(task.estimated_hours for task in tasks), 2
        )

        result = self.generate_json(
            "Proposal Generator Agent",
            """
            Prepare a professional client-facing proposal draft.

            Return JSON fields:
            title, executive_summary, scope, tasks,
            total_estimated_hours, timeline, assumptions,
            unresolved_questions, approval_status.

            Use the supplied scope and task estimates.
            Do not change estimates or invent calendar dates,
            prices, or delivery promises.
            If the timeline is unknown, say it will be agreed
            after clarification.
            Keep approval_status as pending_approval.
            """,
            {
                "client_name": client_name,
                "scope": scope.model_dump(),
                "tasks": [task.model_dump() for task in tasks],
                "total_estimated_hours": total_hours,
                "analysis": analysis.model_dump(),
                "clarification": clarification.model_dump(),
            },
        )

        if not isinstance(result, dict):
            raise ValueError("Proposal Generator returned invalid JSON.")

        # Product settings must come from the Knowledge Brain,
        # not from generated proposal text.
        result["product_settings"] = [
            item.model_dump() for item in settings_verifications
        ]

        result["tasks"] = [task.model_dump() for task in tasks]
        result["total_estimated_hours"] = total_hours
        result["approval_status"] = "pending_approval"

        return ProposalDraft.model_validate(result)

class ChangeDetectionAgent(BaseSOWAgent):
    def detect_changes(
        self,
        original_analysis: TranscriptAnalysis,
        original_scope: ScopeResult,
        follow_up_transcript: str,
    ) -> list[ChangeItem]:
        result = self.generate_json(
            "Follow-up Change Detection Agent",
            """
            Compare the follow-up meeting transcript with the
            original project requirements and scope.

            Identify added, changed, removed, out_of_scope,
            and unchanged items. Explain the impact of each.

            Return JSON with a "changes" array.
            Every item must contain exactly these fields:
            change_type, description, impact,
            requires_estimate_update.

            change_type must be one of:
            added, changed, removed, out_of_scope, unchanged.

            Do not silently rewrite the original scope.
            If no meaningful changes exist, return an empty array.
            """,
            {
                "original_analysis": original_analysis.model_dump(),
                "original_scope": original_scope.model_dump(),
                "follow_up_transcript": follow_up_transcript,
            },
        )

        changes = result.get("changes") if isinstance(result, dict) else None

        if not isinstance(changes, list):
            raise ValueError(
                "Change Detection Agent did not return a changes array."
            )

        normalized = []

        for item in changes:
            if not isinstance(item, dict):
                continue

            change_type = item.get("change_type", item.get("type"))
            description = item.get("description", item.get("item"))

            if not isinstance(change_type, str) or not isinstance(description, str):
                continue

            change_type = change_type.strip().lower().replace("-", "_").replace(" ", "_")

            if change_type not in {
                "added", "changed", "removed", "out_of_scope", "unchanged"
            }:
                continue

            normalized.append(
                ChangeItem.model_validate(
                    {
                        "change_type": change_type,
                        "description": description,
                        "impact": item.get("impact") or "Impact requires human review.",
                        "requires_estimate_update": bool(
                            item.get("requires_estimate_update", False)
                        ),
                    }
                )
            )

        return normalized