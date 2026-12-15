import json
import sqlite3
from pathlib import Path

from app.core.config import settings
from app.models.sow import (
    FollowUpRequest,
    SOWApprovalRequest,
    SOWRecord,
    SOWRequest,
)
from app.services.sow_agents import (
    ChangeDetectionAgent,
    ClarificationAgent,
    ProposalGeneratorAgent,
    ScopeBuilderAgent,
    SettingsVerificationAgent,
    TaskEstimatorAgent,
    TranscriptAnalystAgent,
)


class SOWWorkflow:
    """Coordinates SOW agents and persists projects and approval decisions."""

    def __init__(self, db_path: str | Path | None = None, agents=None):
        self.db_path = Path(db_path or (settings.chroma_dir.parent / "sow.db"))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.agents = agents or {}
        self._initialize_database()

    def _connect(self):
        connection = sqlite3.connect(str(self.db_path), timeout=30)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize_database(self):
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sow_projects (
                    project_id TEXT PRIMARY KEY,
                    client_name TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def _agent(self, name, agent_class):
        if name not in self.agents:
            self.agents[name] = agent_class()
        return self.agents[name]

    def _save(self, record: SOWRecord):
        payload = json.dumps(record.model_dump(), ensure_ascii=False)

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sow_projects (project_id, client_name, record_json)
                VALUES (?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    client_name = excluded.client_name,
                    record_json = excluded.record_json,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (record.project_id, record.client_name, payload),
            )

    def get(self, project_id: str) -> SOWRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT record_json FROM sow_projects WHERE project_id = ?",
                (project_id,),
            ).fetchone()

        if row is None:
            return None

        return SOWRecord.model_validate(json.loads(row["record_json"]))

    def generate(self, request: SOWRequest) -> SOWRecord:
        if self.get(request.project_id) is not None:
            raise ValueError(
                "This project_id already exists. Use a new project_id "
                "to create another SOW."
            )

        analysis = self._agent(
            "analyst", TranscriptAnalystAgent
        ).analyze(request.transcript)

        clarification = self._agent(
            "clarification", ClarificationAgent
        ).identify_questions(analysis)

        scope = self._agent(
            "scope", ScopeBuilderAgent
        ).build_scope(analysis, clarification)

        tasks = self._agent(
            "estimator", TaskEstimatorAgent
        ).estimate_tasks(analysis, scope)

        settings_to_check = list(
            dict.fromkeys(
                analysis.product_settings_to_verify
                + request.product_settings_to_check
            )
        )

        verifications = self._agent(
            "settings", SettingsVerificationAgent
        ).verify(settings_to_check)

        proposal = self._agent(
            "proposal", ProposalGeneratorAgent
        ).generate_proposal(
            client_name=request.client_name,
            scope=scope,
            tasks=tasks,
            analysis=analysis,
            clarification=clarification,
            settings_verifications=verifications,
        )

        # Enforce business rules independently of agent output.
        proposal.total_estimated_hours = round(
            sum(task.estimated_hours for task in tasks),
            2,
        )
        proposal.approval_status = "pending_approval"

        record = SOWRecord(
            project_id=request.project_id,
            client_name=request.client_name,
            transcript=request.transcript,
            analysis=analysis,
            clarification=clarification,
            proposal=proposal,
            approval_status="pending_approval",
        )

        self._save(record)
        return record

    def review(
        self,
        project_id: str,
        decision: SOWApprovalRequest,
    ) -> SOWRecord:
        record = self.get(project_id)
        if record is None:
            raise KeyError("SOW project not found.")

        if record.approval_status != "pending_approval":
            raise ValueError("This SOW is not awaiting approval.")

        record.approval_status = (
            "approved" if decision.decision == "approve" else "rejected"
        )
        record.reviewer = decision.reviewer
        record.review_comment = decision.comment
        record.proposal.approval_status = record.approval_status

        self._save(record)
        return record

    def process_follow_up(
        self,
        project_id: str,
        request: FollowUpRequest,
    ) -> SOWRecord:
        record = self.get(project_id)
        if record is None:
            raise KeyError("SOW project not found.")

        if record.approval_status != "approved":
            raise ValueError(
                "The original SOW must be approved before processing "
                "a follow-up meeting."
            )

        changes = self._agent(
            "change_detector", ChangeDetectionAgent
        ).detect_changes(
            original_analysis=record.analysis,
            original_scope=record.proposal.scope,
            follow_up_transcript=request.transcript,
        )

        record.follow_up_changes.extend(changes)

        # Changes require a fresh human review before the revised
        # scope or proposal can be treated as approved.
        record.approval_status = "pending_approval"
        record.proposal.approval_status = "pending_approval"
        record.reviewer = None
        record.review_comment = (
            "Follow-up meeting processed. Review the detected changes."
        )

        self._save(record)
        return record
