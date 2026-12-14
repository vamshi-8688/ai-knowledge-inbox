import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.api.routes import sow as sow_routes
from app.core.security import require_api_key
from app.models.sow import (
    ChangeItem,
    ClarificationResult,
    ProposalDraft,
    ScopeResult,
    SettingVerification,
    TaskEstimate,
    TranscriptAnalysis,
)
from app.services.sow_workflow import SOWWorkflow


class FakeAnalyst:
    def analyze(self, transcript):
        return TranscriptAnalysis(
            project_goal="Build a customer portal",
            requirements=["Login"],
            constraints=["Use existing API"],
        )


class FakeClarification:
    def identify_questions(self, analysis):
        return ClarificationResult(
            questions=["Which hosting provider?"],
            ready_for_scoping=True,
        )


class FakeScope:
    def build_scope(self, analysis, clarification):
        return ScopeResult(
            title="Customer Portal",
            summary="Customer portal implementation",
            deliverables=["Login"],
            exclusions=["Mobile application"],
            milestones=["Implementation"],
            acceptance_criteria=["Login works"],
        )


class FakeEstimator:
    def estimate_tasks(self, analysis, scope):
        return [
            TaskEstimate(
                task="Build login",
                description="Implement login",
                role="Developer",
                estimated_hours=5,
                confidence="medium",
                rationale="Basic login feature",
            )
        ]


class FakeSettings:
    def verify(self, settings_to_check):
        return [
            SettingVerification(
                setting=item,
                status="unverified",
                answer="Not documented",
                sources=[],
            )
            for item in settings_to_check
        ]


class FakeProposal:
    def generate_proposal(
        self,
        client_name,
        scope,
        tasks,
        analysis,
        clarification,
        settings_verifications,
    ):
        return ProposalDraft(
            title="Portal Proposal",
            executive_summary="A portal proposal",
            scope=scope,
            tasks=tasks,
            total_estimated_hours=5,
            timeline="To be agreed",
            approval_status="approved",
        )


class FakeChangeDetector:
    def detect_changes(
        self,
        original_analysis,
        original_scope,
        follow_up_transcript,
    ):
        return [
            ChangeItem(
                change_type="added",
                description="Add reporting",
                impact="Additional effort",
                requires_estimate_update=True,
            )
        ]


@pytest.fixture
def client(tmp_path, monkeypatch):
    agents = {
        "analyst": FakeAnalyst(),
        "clarification": FakeClarification(),
        "scope": FakeScope(),
        "estimator": FakeEstimator(),
        "settings": FakeSettings(),
        "proposal": FakeProposal(),
        "change_detector": FakeChangeDetector(),
    }

    test_workflow = SOWWorkflow(
        db_path=tmp_path / "api_sow.db",
        agents=agents,
    )

    monkeypatch.setattr(sow_routes, "workflow", test_workflow)

    app.dependency_overrides[require_api_key] = lambda: True

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.pop(require_api_key, None)


def create_project(client, project_id="api-project-1"):
    return client.post(
        "/sow/generate",
        json={
            "project_id": project_id,
            "client_name": "API Test Client",
            "transcript": "We need a customer portal with login.",
        },
    )


def test_generate_sow_endpoint(client):
    response = create_project(client)

    assert response.status_code == 200
    assert response.json()["approval_status"] == "pending_approval"


def test_get_sow_endpoint(client):
    create_project(client)

    response = client.get("/sow/api-project-1")

    assert response.status_code == 200
    assert response.json()["client_name"] == "API Test Client"


def test_approve_sow_endpoint(client):
    create_project(client)

    response = client.post(
        "/sow/api-project-1/approve",
        json={
            "decision": "approve",
            "reviewer": "API Reviewer",
            "comment": "Approved after review",
        },
    )

    assert response.status_code == 200
    assert response.json()["approval_status"] == "approved"


def test_follow_up_endpoint_requires_original_approval(client):
    create_project(client)

    response = client.post(
        "/sow/api-project-1/follow-up",
        json={"transcript": "Please add reporting."},
    )

    assert response.status_code == 409


def test_follow_up_endpoint_detects_changes(client):
    create_project(client)

    client.post(
        "/sow/api-project-1/approve",
        json={"decision": "approve", "reviewer": "Reviewer"},
    )

    response = client.post(
        "/sow/api-project-1/follow-up",
        json={"transcript": "Please add reporting."},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["approval_status"] == "pending_approval"
    assert data["follow_up_changes"][0]["change_type"] == "added"


def test_duplicate_project_endpoint_returns_conflict(client):
    create_project(client)

    response = create_project(client)

    assert response.status_code == 409


def test_unknown_project_endpoint_returns_not_found(client):
    response = client.get("/sow/unknown-project")

    assert response.status_code == 404
