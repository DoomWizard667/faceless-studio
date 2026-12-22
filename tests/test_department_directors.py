import json

import pytest

from faceless.agents.base import Agent, AgentResult
from faceless.agents.contracts import Severity, TaskStatus
from faceless.agents.departments import (
    AudioVisualDirector,
    CreativeDirector,
    PostProductionDirector,
)


class SuccessfulAgent(Agent):
    name = "Scripteur"
    role = "writes a story"

    def run(self, context):
        return AgentResult(
            ok=True,
            artifacts={"text": "A story", "story": object()},
            notes=["done"],
        )


class BrokenAgent(Agent):
    name = "Scripteur"
    role = "broken specialist"

    def run(self, context):
        raise RuntimeError("controlled test failure")


def test_department_director_returns_structured_success_report():
    result, report = CreativeDirector().execute(
        SuccessfulAgent(), {}, task_id="story-01",
        objective="Write the story", deliverable="story.json",
    )

    assert result.ok is True
    assert report.status is TaskStatus.SUCCEEDED
    assert report.agent == "Scripteur"
    assert report.artifacts == {
        "text": "A story",
        "story": {"type": "object"},
    }
    json.dumps(report.to_dict())
    assert report.notes == [
        "Objectif : Write the story",
        "Livrable : story.json",
        "done",
    ]


def test_department_director_converts_agent_exception_to_failure_report():
    result, report = CreativeDirector().execute(
        BrokenAgent(), {}, task_id="story-02",
        objective="Write the story", deliverable="story.json",
    )

    assert result.ok is False
    assert report.status is TaskStatus.FAILED
    assert report.issues[0].code == "AGENT_EXECUTION_ERROR"
    assert report.issues[0].severity is Severity.ERROR


def test_director_rejects_specialist_outside_its_department():
    with pytest.raises(ValueError, match="not assigned"):
        AudioVisualDirector().execute(
            SuccessfulAgent(), {}, task_id="wrong-01",
            objective="Wrong department", deliverable="output",
        )


def test_departments_have_non_overlapping_responsibilities():
    assert CreativeDirector.specialists == ("Scripteur",)
    assert AudioVisualDirector.specialists == ("VoixOff", "Artiste")
    assert PostProductionDirector.specialists == ("Monteur",)
