"""任务模型 — 可编排的工作单元."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .enums import TaskStatus, Priority


@dataclass
class Task:
    """编排系统中的基本工作单元."""

    name: str
    description: str = ""
    task_type: str = "generic"
    priority: Priority = Priority.NORMAL
    timeout: float = 300.0
    max_retries: int = 2

    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: TaskStatus = TaskStatus.PENDING
    payload: dict[str, Any] = field(default_factory=dict)
    dependencies: list[str] = field(default_factory=list)
    assigned_agent: str | None = None
    retry_count: int = 0
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    started_at: str | None = None
    completed_at: str | None = None
    error_message: str | None = None

    def mark_running(self) -> None:
        self.status = TaskStatus.RUNNING
        self.started_at = datetime.now().isoformat()

    def mark_completed(self, result: dict[str, Any] | None = None) -> None:
        self.status = TaskStatus.COMPLETED
        self.completed_at = datetime.now().isoformat()
        if result:
            self.payload["_result"] = result

    def mark_failed(self, error: str) -> None:
        self.status = TaskStatus.FAILED
        self.completed_at = datetime.now().isoformat()
        self.error_message = error

    def can_retry(self) -> bool:
        return self.retry_count < self.max_retries

    def mark_retrying(self) -> None:
        self.status = TaskStatus.RETRYING
        self.retry_count += 1


@dataclass
class TaskResult:
    """任务执行结果."""

    task_id: str
    success: bool
    data: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    agent_id: str = ""
    duration_ms: float = 0.0
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
