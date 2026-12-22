import json

import pytest

from faceless.agents.base import Agent, AgentResult, QAResult
from faceless.agents.contracts import Severity, TaskStatus
from faceless.agents.director import Realisateur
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
        "Tentative : 1/1",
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



class RetryAgent(Agent):
    name = "Scripteur"
    role = "writes a story with retries"

    def run(self, context):
        return AgentResult(ok=True, artifacts={
            "seen_attempt": context["attempt"],
            "seen_feedback": context.get("revision_feedback", []),
        })


class RetryQA:
    name = "RetryQA"

    def check(self, context):
        if context["attempt"] < 2:
            return QAResult(ok=False, score=0.2, issues=["first attempt rejected"])
        return QAResult(ok=True, score=0.95)


class BrokenQA:
    name = "BrokenQA"

    def check(self, context):
        raise RuntimeError("controlled QA failure")


def test_realisateur_increments_attempt_and_records_applied_correction():
    director = Realisateur(verbose=False)
    context = {}

    ok = director._stage(
        "Écriture",
        RetryAgent(),
        CreativeDirector(),
        [RetryQA()],
        context,
        retry=1,
    )

    assert ok is True
    assert context["seen_attempt"] == 2
    assert context["seen_feedback"] == [{
        "quality_agent": "RetryQA",
        "issues": ["first attempt rejected"],
        "attempt": 1,
    }]
    assert len(director.history) == 2
    first_report = director.history[0]["agent_report"]
    assert first_report["status"] == TaskStatus.NEEDS_REVISION.value
    assert first_report["corrections"][0]["attempt"] == 1
    assert first_report["corrections"][0]["applied"] is False
    assert context["correction_request"][0]["issues"] == ["first attempt rejected"]
    second_report = director.history[1]["agent_report"]
    assert second_report["status"] == TaskStatus.SUCCEEDED.value
    assert second_report["corrections"][0]["applied"] is True


def test_realisateur_records_quality_checker_exception_without_crashing():
    director = Realisateur(verbose=False)

    ok = director._stage(
        "Écriture",
        RetryAgent(),
        CreativeDirector(),
        [BrokenQA()],
        {},
        retry=0,
    )

    assert ok is False
    assert director.history[0]["qa"][0]["ok"] is False
    assert "controlled QA failure" in director.history[0]["qa"][0]["issues"][0]
    assert director.history[0]["agent_report"]["status"] == TaskStatus.NEEDS_REVISION.value



class FeedbackAwareAgent(Agent):
    name = "Scripteur"
    role = "uses QA feedback"

    def run(self, context):
        return AgentResult(
            ok=True,
            artifacts={"feedback": context.get("revision_feedback", [])},
        )


def test_department_director_exposes_structured_feedback_to_specialist():
    context = {
        "correction_request": [{
            "quality_agent": "QualitéHistoire",
            "issues": ["hook trop long"],
            "attempt": 1,
        }]
    }
    result, report = CreativeDirector().execute(
        FeedbackAwareAgent(), context, task_id="story-revision",
        objective="Revise story", deliverable="story.json", attempt=2,
        max_attempts=2,
    )

    assert result.ok is True
    assert result.artifacts["feedback"][0]["issues"] == ["hook trop long"]
    assert "QA revision requested by QualitéHistoire: hook trop long" in report.notes
    assert report.notes[-1] == "Retours QA transmis : 1"
