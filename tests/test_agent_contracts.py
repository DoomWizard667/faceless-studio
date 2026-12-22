import json

import pytest

from faceless.agents.contracts import (
    AgentReport,
    AgentTask,
    CorrectionRecord,
    Severity,
    TaskIssue,
    TaskStatus,
)


def test_task_round_trip_is_json_serializable():
    task = AgentTask(
        task_id="story-01",
        owner="Scripteur",
        objective="Write a short story",
        deliverable="story.json",
        instructions=["Keep one central twist"],
        acceptance_criteria=["At least five scenes"],
        dependencies=["brief-01"],
        max_attempts=3,
    )

    restored = AgentTask.from_dict(json.loads(json.dumps(task.to_dict())))

    assert restored == task
    assert restored.status is TaskStatus.PENDING


def test_report_round_trip_keeps_issues_and_corrections():
    report = AgentReport(
        task_id="visual-02",
        agent="Storyboard",
        status=TaskStatus.NEEDS_REVISION,
        score=0.55,
        issues=[TaskIssue("SCENE_MISMATCH", "The red door is missing", Severity.ERROR,
                          "Add a clear red door to scene 4")],
        corrections=[CorrectionRecord(1, "Scene 4 must show the red door", "ArtDirector")],
    )

    restored = AgentReport.from_dict(json.loads(json.dumps(report.to_dict())))

    assert restored == report
    assert restored.issues[0].severity is Severity.ERROR
    assert restored.corrections[0].applied is False


@pytest.mark.parametrize("score", [-0.1, 1.1])
def test_report_rejects_invalid_score(score):
    with pytest.raises(ValueError):
        AgentReport(task_id="task", agent="reviewer", status=TaskStatus.FAILED, score=score)


def test_task_rejects_attempt_above_limit():
    with pytest.raises(ValueError):
        AgentTask("task", "agent", "objective", "file", attempt=3, max_attempts=2)
