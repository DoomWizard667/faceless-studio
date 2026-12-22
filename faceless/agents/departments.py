"""Department-level orchestration for specialist agents.

Directors coordinate existing deterministic specialists; they do not introduce
LLM calls or change the media-generation implementations.
"""
from __future__ import annotations

from .base import Agent, AgentResult
from .contracts import AgentReport, AgentTask, Severity, TaskIssue, TaskStatus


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
    ) -> tuple[AgentResult, AgentReport]:
        if agent.name not in self.specialists:
            raise ValueError(f"{agent.name} is not assigned to {self.name}")

        task = AgentTask(
            task_id=task_id,
            owner=agent.name,
            objective=objective,
            deliverable=deliverable,
            instructions=[f"Department: {self.name}", f"Specialist role: {agent.role}"],
            acceptance_criteria=["The specialist returns a successful result."],
            max_attempts=1,
            status=TaskStatus.RUNNING,
        )
        try:
            result = agent.run(context)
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
        report = AgentReport(
            task_id=task.task_id,
            agent=agent.name,
            status=task.status,
            artifacts=result.artifacts,
            notes=[
                f"Objectif : {task.objective}",
                f"Livrable : {task.deliverable}",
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
