"""Department-level orchestration for specialist agents.

Directors coordinate deterministic specialists and pass structured QA feedback
back to them on revision attempts.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from .base import Agent, AgentResult
from .contracts import AgentReport, AgentTask, Severity, TaskIssue, TaskStatus


def _json_safe(value: Any) -> Any:
    """Keep reports JSON-serializable without altering live pipeline artifacts."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]
    return {"type": type(value).__name__}


def _normalize_feedback(context: dict) -> list[dict[str, Any]]:
    """Return a stable, serializable list of QA findings for a specialist."""
    feedback = context.get("correction_request") or []
    normalized = []
    for item in feedback:
        if not isinstance(item, dict):
            continue
        issues = item.get("issues") or []
        normalized.append({
            "quality_agent": str(item.get("quality_agent", "Contrôle qualité")),
            "issues": [str(issue) for issue in issues],
            "attempt": int(item.get("attempt", 1)),
        })
    return normalized


class DepartmentDirector:
    """Supervises a defined group of specialist agents and standardizes reports."""

    name = "department"
    specialists: tuple[str, ...] = ()

    def execute(
        self,
        agent: Agent,
        context: dict,
        *,
        task_id: str,
        objective: str,
        deliverable: str,
        attempt: int = 1,
        max_attempts: int = 1,
    ) -> tuple[AgentResult, AgentReport]:
        if agent.name not in self.specialists:
            raise ValueError(f"{agent.name} is not assigned to {self.name}")

        feedback = _normalize_feedback(context)
        instructions = [f"Department: {self.name}", f"Specialist role: {agent.role}"]
        for item in feedback:
            for issue in item["issues"]:
                instructions.append(
                    f"QA revision requested by {item['quality_agent']}: {issue}"
                )

        task = AgentTask(
            task_id=task_id,
            owner=agent.name,
            objective=objective,
            deliverable=deliverable,
            instructions=instructions,
            acceptance_criteria=["The specialist returns a successful result."],
            attempt=attempt,
            max_attempts=max_attempts,
            status=TaskStatus.RUNNING,
            metadata={"revision_feedback": feedback},
        )
        # Give the specialist an isolated context: it can inspect feedback and
        # adapt its work without mutating the orchestrator's control fields.
        execution_context = dict(context)
        execution_context["revision_feedback"] = feedback
        execution_context["revision_instructions"] = [
            instruction for instruction in instructions
            if instruction.startswith("QA revision requested")
        ]
        try:
            result = agent.run(execution_context)
        except Exception as exc:
            task.status = TaskStatus.FAILED
            report = AgentReport(
                task_id=task.task_id,
                agent=agent.name,
                status=TaskStatus.FAILED,
                issues=[
                    TaskIssue(
                        code="AGENT_EXECUTION_ERROR",
                        message=f"{type(exc).__name__}: {exc}",
                        severity=Severity.ERROR,
                        correction="Inspect the specialist error and retry after correcting its cause.",
                    )
                ],
            )
            return AgentResult(ok=False, notes=["Échec d'exécution de l'agent spécialiste."]), report

        task.status = TaskStatus.SUCCEEDED if result.ok else TaskStatus.NEEDS_REVISION
        issues = []
        if not result.ok:
            issues.append(
                TaskIssue(
                    code="AGENT_REPORTED_FAILURE",
                    message=f"{agent.name} a signalé un échec sans fournir de détail structuré.",
                    severity=Severity.ERROR,
                    correction="Inspecter les notes de l'agent et corriger la cause avant une nouvelle tentative.",
                )
            )
        report = AgentReport(
            task_id=task.task_id,
            agent=agent.name,
            status=task.status,
            artifacts=_json_safe(result.artifacts),
            issues=issues,
            notes=[
                f"Objectif : {task.objective}",
                f"Livrable : {task.deliverable}",
                f"Tentative : {task.attempt}/{task.max_attempts}",
                *([f"Retours QA transmis : {sum(len(item['issues']) for item in feedback)}"] if feedback else []),
                *[
                    f"QA revision requested by {item['quality_agent']}: {issue}"
                    for item in feedback
                    for issue in item["issues"]
                ],
                *result.notes,
            ],
        )
        return result, report


class CreativeDirector(DepartmentDirector):
    name = "Direction créative"
    specialists = ("Scripteur",)


class AudioVisualDirector(DepartmentDirector):
    name = "Direction audiovisuelle"
    specialists = ("VoixOff", "Artiste")


class PostProductionDirector(DepartmentDirector):
    name = "Direction postproduction"
    specialists = ("Monteur",)
