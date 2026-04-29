"""状态存储 — 任务与工作流的状态持久化."""

from __future__ import annotations

import json
import os
import asyncio
from pathlib import Path
from typing import Any

from ..core.task import Task
from ..core.enums import TaskStatus
from ..utils.logging import get_logger


class StateStore:
    """基于 JSON 文件的状态持久化存储."""

    def __init__(self, base_path: str = ".orchestration_state") -> None:
        self._base_path = Path(base_path)
        self._base_path.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        self._logger = get_logger("StateStore")

    async def save_task(self, task: Task) -> None:
        async with self._lock:
            path = self._base_path / f"task_{task.id}.json"
            data = {
                "id": task.id,
                "name": task.name,
                "status": task.status.value,
                "priority": task.priority.value,
                "payload": task.payload,
                "assigned_agent": task.assigned_agent,
                "error_message": task.error_message,
                "created_at": task.created_at,
                "started_at": task.started_at,
                "completed_at": task.completed_at,
            }
            await asyncio.to_thread(path.write_text, json.dumps(data, indent=2, ensure_ascii=False))

    async def load_task(self, task_id: str) -> dict[str, Any] | None:
        path = self._base_path / f"task_{task_id}.json"
        if not path.exists():
            return None
        return json.loads(await asyncio.to_thread(path.read_text, encoding="utf-8"))

    async def save_workflow_state(
        self, workflow_id: str, state: dict[str, Any]
    ) -> None:
        async with self._lock:
            path = self._base_path / f"workflow_{workflow_id}.json"
            await asyncio.to_thread(path.write_text, json.dumps(state, indent=2, ensure_ascii=False))

    async def load_workflow_state(self, workflow_id: str) -> dict[str, Any] | None:
        path = self._base_path / f"workflow_{workflow_id}.json"
        if not path.exists():
            return None
        return json.loads(await asyncio.to_thread(path.read_text, encoding="utf-8"))

    async def list_tasks(self, status: TaskStatus | None = None) -> list[str]:
        result: list[str] = []
        for f in self._base_path.glob("task_*.json"):
            task_id = f.stem.replace("task_", "")
            if status:
                data = json.loads(f.read_text(encoding="utf-8"))
                if data.get("status") == status.value:
                    result.append(task_id)
            else:
                result.append(task_id)
        return result

    async def cleanup(self, older_than_hours: float = 24) -> int:
        """清理过期状态文件."""
        import time
        threshold = time.time() - older_than_hours * 3600
        count = 0
        for f in self._base_path.glob("*.json"):
            if f.stat().st_mtime < threshold:
                f.unlink()
                count += 1
        return count
