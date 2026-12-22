"""Structured contracts shared by Faceless Studio agents.

These models deliberately have no dependency on an LLM provider or orchestration
framework, so deterministic agents and optional AI-backed agents can use them.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    NEEDS_REVISION = "needs_revision"
    FAILED = "failed"
    BLOCKED = "blocked"


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


@dataclass
class TaskIssue:
    code: str
    message: str
    severity: Severity = Severity.WARNING
    correction: str = ""

    def __post_init__(self) -> None:
        if not self.code.strip():
            raise ValueError("issue code must not be empty")
        if not self.message.strip():
            raise ValueError("issue message must not be empty")
        if not isinstance(self.severity, Severity):
            self.severity = Severity(self.severity)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["severity"] = self.severity.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskIssue":
        return cls(**data)


@dataclass
class CorrectionRecord:
    attempt: int
    summary: str
    requested_by: str = ""
    applied: bool = False

    def __post_init__(self) -> None:
        if self.attempt < 1:
            raise ValueError("correction attempt must be >= 1")
        if not self.summary.strip():
            raise ValueError("correction summary must not be empty")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AgentTask:
    task_id: str
    owner: str
    objective: str
    deliverable: str
    instructions: list[str] = field(default_factory=list)
    acceptance_criteria: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    status: TaskStatus = TaskStatus.PENDING
    attempt: int = 1
    max_attempts: int = 1
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for name in ("task_id", "owner", "objective", "deliverable"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} must not be empty")
        if not isinstance(self.status, TaskStatus):
            self.status = TaskStatus(self.status)
        if self.attempt < 1:
            raise ValueError("attempt must be >= 1")
        if self.max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        if self.attempt > self.max_attempts:
            raise ValueError("attempt cannot exceed max_attempts")
        self.instructions = list(self.instructions)
        self.acceptance_criteria = list(self.acceptance_criteria)
        self.dependencies = list(self.dependencies)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["status"] = self.status.value
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AgentTask":
        return cls(**data)


@dataclass
class AgentReport:
    task_id: str
    agent: str
    status: TaskStatus
    score: float | None = None
    artifacts: dict[str, Any] = field(default_factory=dict)
    issues: list[TaskIssue] = field(default_factory=list)
    corrections: list[CorrectionRecord] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.task_id.strip() or not self.agent.strip():
            raise ValueError("task_id and agent must not be empty")
        if not isinstance(self.status, TaskStatus):
            self.status = TaskStatus(self.status)
        if self.score is not None and not 0.0 <= self.score <= 1.0:
            raise ValueError("score must be between 0.0 and 1.0")
        self.issues = [
            issue if isinstance(issue, TaskIssue) else TaskIssue.from_dict(issue)
            for issue in self.issues
        ]
        self.corrections = [
            correction if isinstance(correction, CorrectionRecord)
            else CorrectionRecord(**correction)
            for correction in self.corrections
        ]

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "agent": self.agent,
            "status": self.status.value,
            "score": self.score,
            "artifacts": self.artifacts,
            "issues": [issue.to_dict() for issue in self.issues],
            "corrections": [correction.to_dict() for correction in self.corrections],
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AgentReport":
        return cls(**data)
