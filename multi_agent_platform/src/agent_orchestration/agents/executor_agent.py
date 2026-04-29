"""执行 Agent — 负责执行具体操作、调用外部服务、落盘结果."""

from __future__ import annotations

from typing import Any

from ..core.agent import BaseAgent, AgentCapability
from ..core.task import Task, TaskResult
from ..utils.logging import get_logger


class ExecutorAgent(BaseAgent):
    """执行智能体：执行外部操作、API 调用、文件写入."""

    def __init__(self, name: str = "ExecutorAgent") -> None:
        capability = AgentCapability(
            task_types=["exec.api_call", "exec.file_write", "exec.notify"],
            max_concurrent=4,
        )
        super().__init__(name=name, agent_type="executor", capability=capability)
        self._logger = get_logger(f"ExecutorAgent.{name}")

    async def execute(self, task: Task) -> TaskResult:
        self._logger.info(f"Executing: {task.name}")
        result = TaskResult(task_id=task.id, success=True, agent_id=self.id)

        if task.task_type == "exec.api_call":
            result.data = await self._api_call(task.payload)
        elif task.task_type == "exec.file_write":
            result.data = await self._file_write(task.payload)
        elif task.task_type == "exec.notify":
            result.data = await self._notify(task.payload)
        else:
            result.data = {"message": f"Unknown exec type: {task.task_type}"}

        return result

    async def _api_call(self, payload: dict[str, Any]) -> dict[str, Any]:
        await self._simulate_work(0.4)
        endpoint = payload.get("endpoint", "/")
        method = payload.get("method", "GET")
        return {
            "action": "api_call",
            "method": method,
            "endpoint": endpoint,
            "status_code": 200,
            "response_size": 1024,
            "latency_ms": 120,
        }

    async def _file_write(self, payload: dict[str, Any]) -> dict[str, Any]:
        await self._simulate_work(0.15)
        path = payload.get("path", "/tmp/output.json")
        content_size = len(payload.get("content", ""))
        return {
            "action": "file_write",
            "path": path,
            "bytes_written": content_size or payload.get("size_estimate", 0),
            "success": True,
        }

    async def _notify(self, payload: dict[str, Any]) -> dict[str, Any]:
        await self._simulate_work(0.1)
        channels = payload.get("channels", ["email"])
        return {
            "action": "notify",
            "channels": channels,
            "sent": len(channels),
            "message_length": len(payload.get("message", "")),
        }

    async def _simulate_work(self, duration: float) -> None:
        import asyncio
        await asyncio.sleep(duration)
