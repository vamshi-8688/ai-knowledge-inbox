import pytest

from app.models.sow import (
    ChangeItem,
    ClarificationResult,
    FollowUpRequest,
    ProposalDraft,
    SOWApprovalRequest,
    SOWRequest,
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
            requirements=["Login", "Dashboard"],
            constraints=["Use existing API"],
            assumptions=["Client supplies branding"],
            risks=["API availability"],
            missing_information=["Hosting preference"],
            product_settings_to_verify=["Custom fields"],
        )


class FakeClarification:
    def identify_questions(self, analysis):
        return ClarificationResult(
            questions=["Which hosting provider should be used?"],
            ready_for_scoping=True,
        )


class FakeScope:
    def build_scope(self, analysis, clarification):
        return ScopeResult(
            title="Customer Portal",
            summary="A portal for customers.",
            deliverables=["Login", "Dashboard"],
            exclusions=["Mobile application"],
            milestones=["Design", "Implementation", "Testing"],
            acceptance_criteria=["Users can log in successfully"],
        )


class FakeEstimator:
    def estimate_tasks(self, analysis, scope):
        return [
            TaskEstimate(
                task="Backend",
                description="Implement API integration",
                role="Backend Developer",
                estimated_hours=5,
                confidence="medium",
                rationale="Existing API is available",
            ),
            TaskEstimate(
                task="Frontend",
                description="Build portal screens",
                role="Frontend Developer",
                estimated_hours=8,
                confidence="medium",
                rationale="Two screens are required",
            ),
        ]


class FakeSettings:
    def __init__(self):
        self.received_settings = []

    def verify(self, settings_to_check):
        self.received_settings = settings_to_check
        return [
            SettingVerification(
                setting=item,
                status="unverified",
                answer="Not established by the available evidence.",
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
            title="Customer Portal Proposal",
            executive_summary=f"Proposal for {client_name}",
            scope=scope,
            tasks=tasks,
            total_estimated_hours=999,
            timeline="To be agreed after clarification",
            assumptions=analysis.assumptions,
            unresolved_questions=clarification.questions,
            product_settings=settings_verifications,
            approval_status="approved",
        )


class FakeChangeDetector:
    def __init__(self):
        self.called = False

    def detect_changes(
        self,
        original_analysis,
        original_scope,
        follow_up_transcript,
    ):
        self.called = True
        return [
            ChangeItem(
                change_type="added",
                description="Add reporting dashboard",
                impact="Additional development effort",
                requires_estimate_update=True,
            )
        ]


def make_workflow(tmp_path):
    settings_agent = FakeSettings()
    change_agent = FakeChangeDetector()

    agents = {
        "analyst": FakeAnalyst(),
        "clarification": FakeClarification(),
        "scope": FakeScope(),
        "estimator": FakeEstimator(),
        "settings": settings_agent,
        "proposal": FakeProposal(),
        "change_detector": change_agent,
    }

    workflow = SOWWorkflow(
        db_path=tmp_path / "test_sow.db",
        agents=agents,
    )

    return workflow, settings_agent, change_agent


def make_request(project_id="project-001", settings=None):
    return SOWRequest(
        project_id=project_id,
        client_name="Example Client",
        transcript="Client needs a customer portal with login and dashboard.",
        product_settings_to_check=settings or [],
    )


def approve(workflow, project_id="project-001"):
    return workflow.review(
        project_id,
        SOWApprovalRequest(
            decision="approve",
            reviewer="Human Reviewer",
            comment="Reviewed",
        ),
    )


def test_generate_creates_pending_proposal(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    record = workflow.generate(make_request())

    assert record.approval_status == "pending_approval"
    assert record.proposal.approval_status == "pending_approval"


def test_generated_proposal_total_is_calculated_from_tasks(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    record = workflow.generate(make_request())

    assert record.proposal.total_estimated_hours == 13


def test_generate_persists_project(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    assert workflow.get("project-001") is not None


def test_project_can_be_loaded_by_new_workflow_instance(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    reopened = SOWWorkflow(db_path=tmp_path / "test_sow.db")
    record = reopened.get("project-001")

    assert record is not None
    assert record.client_name == "Example Client"


def test_unknown_project_returns_none(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)

    assert workflow.get("missing-project") is None


def test_duplicate_project_id_is_rejected(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    with pytest.raises(ValueError, match="already exists"):
        workflow.generate(make_request())


def test_generated_record_keeps_original_transcript(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    request = make_request()
    record = workflow.generate(request)

    assert record.transcript == request.transcript


def test_generated_record_contains_scope_deliverables(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    record = workflow.generate(make_request())

    assert "Login" in record.proposal.scope.deliverables


def test_generated_record_contains_task_estimates(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    record = workflow.generate(make_request())

    assert len(record.proposal.tasks) == 2


def test_generated_record_contains_clarification_questions(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    record = workflow.generate(make_request())

    assert record.clarification.questions


def test_analysis_settings_are_sent_for_verification(tmp_path):
    workflow, settings_agent, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    assert "Custom fields" in settings_agent.received_settings


def test_request_settings_are_sent_for_verification(tmp_path):
    workflow, settings_agent, _ = make_workflow(tmp_path)
    workflow.generate(make_request(settings=["Payment gateway"]))

    assert "Payment gateway" in settings_agent.received_settings


def test_duplicate_settings_are_deduplicated(tmp_path):
    workflow, settings_agent, _ = make_workflow(tmp_path)
    workflow.generate(make_request(settings=["Custom fields"]))

    assert settings_agent.received_settings.count("Custom fields") == 1


def test_approve_changes_project_status(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    record = approve(workflow)

    assert record.approval_status == "approved"


def test_approve_updates_proposal_status(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    record = approve(workflow)

    assert record.proposal.approval_status == "approved"


def test_approve_records_reviewer(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    record = approve(workflow)

    assert record.reviewer == "Human Reviewer"


def test_reject_changes_project_status(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    record = workflow.review(
        "project-001",
        SOWApprovalRequest(
            decision="reject",
            reviewer="Reviewer",
            comment="Needs revision",
        ),
    )

    assert record.approval_status == "rejected"


def test_reject_updates_proposal_status(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    record = workflow.review(
        "project-001",
        SOWApprovalRequest(decision="reject", reviewer="Reviewer"),
    )

    assert record.proposal.approval_status == "rejected"


def test_review_unknown_project_raises_key_error(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)

    with pytest.raises(KeyError):
        approve(workflow, "missing-project")


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_cannot_review_project_twice(tmp_path, decision):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    workflow.review(
        "project-001",
        SOWApprovalRequest(decision=decision, reviewer="Reviewer"),
    )

    with pytest.raises(ValueError, match="not awaiting approval"):
        approve(workflow)


def test_follow_up_requires_original_approval(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())

    with pytest.raises(ValueError, match="must be approved"):
        workflow.process_follow_up(
            "project-001",
            FollowUpRequest(transcript="Add reporting dashboard."),
        )


def test_follow_up_calls_change_detector(tmp_path):
    workflow, _, change_agent = make_workflow(tmp_path)
    workflow.generate(make_request())
    approve(workflow)

    workflow.process_follow_up(
        "project-001",
        FollowUpRequest(transcript="Please add a reporting dashboard."),
    )

    assert change_agent.called is True


def test_follow_up_stores_detected_changes(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())
    approve(workflow)

    record = workflow.process_follow_up(
        "project-001",
        FollowUpRequest(transcript="Please add a reporting dashboard."),
    )

    assert len(record.follow_up_changes) == 1
    assert record.follow_up_changes[0].change_type == "added"


def test_follow_up_requires_new_human_approval(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())
    approve(workflow)

    record = workflow.process_follow_up(
        "project-001",
        FollowUpRequest(transcript="Please add a reporting dashboard."),
    )

    assert record.approval_status == "pending_approval"
    assert record.proposal.approval_status == "pending_approval"


def test_follow_up_is_persisted(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())
    approve(workflow)

    workflow.process_follow_up(
        "project-001",
        FollowUpRequest(transcript="Please add a reporting dashboard."),
    )

    reopened = SOWWorkflow(db_path=tmp_path / "test_sow.db")
    record = reopened.get("project-001")

    assert len(record.follow_up_changes) == 1


def test_follow_up_unknown_project_raises_key_error(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)

    with pytest.raises(KeyError):
        workflow.process_follow_up(
            "missing-project",
            FollowUpRequest(transcript="Add a reporting dashboard."),
        )


def test_approved_project_can_be_approved_again_after_follow_up(tmp_path):
    workflow, _, _ = make_workflow(tmp_path)
    workflow.generate(make_request())
    approve(workflow)

    workflow.process_follow_up(
        "project-001",
        FollowUpRequest(transcript="Add a reporting dashboard."),
    )

    record = approve(workflow)

    assert record.approval_status == "approved"
