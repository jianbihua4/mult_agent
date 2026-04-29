"""数据 Agent — 负责数据采集、清洗、转换."""

from __future__ import annotations

from typing import Any

from ..core.agent import BaseAgent, AgentCapability
from ..core.task import Task, TaskResult
from ..utils.logging import get_logger


class DataAgent(BaseAgent):
    """数据智能体：采集源数据、执行清洗与转换."""

    def __init__(self, name: str = "DataAgent") -> None:
        capability = AgentCapability(
            task_types=["data.fetch", "data.transform", "data.validate"],
            max_concurrent=5,
        )
        super().__init__(name=name, agent_type="data", capability=capability)
        self._logger = get_logger(f"DataAgent.{name}")

    async def execute(self, task: Task) -> TaskResult:
        self._logger.info(f"Processing: {task.name} (type={task.task_type})")
        result = TaskResult(task_id=task.id, success=True, agent_id=self.id)

        if task.task_type == "data.fetch":
            result.data = await self._fetch(task.payload)
        elif task.task_type == "data.transform":
            result.data = await self._transform(task.payload)
        elif task.task_type == "data.validate":
            result.data = await self._validate(task.payload)
        else:
            result.data = {"message": f"Unknown task type: {task.task_type}"}

        return result

    async def _fetch(self, payload: dict[str, Any]) -> dict[str, Any]:
        source = payload.get("source", "unknown")
        await self._simulate_work()
        return {
            "action": "fetch",
            "source": source,
            "records": payload.get("count", 100),
            "schema": payload.get("schema", []),
        }

    async def _transform(self, payload: dict[str, Any]) -> dict[str, Any]:
        operations = payload.get("operations", [])
        await self._simulate_work()
        return {
            "action": "transform",
            "operations_applied": len(operations),
            "input_rows": payload.get("input_rows", 0),
            "output_rows": payload.get("input_rows", 0),
        }

    async def _validate(self, payload: dict[str, Any]) -> dict[str, Any]:
        rules = payload.get("rules", [])
        await self._simulate_work()
        passed = int(len(rules) * 0.85)
        return {
            "action": "validate",
            "total_rules": len(rules),
            "passed": passed,
            "failed": len(rules) - passed,
            "valid": len(rules) == passed,
        }

    async def _simulate_work(self) -> None:
        import asyncio
        await asyncio.sleep(0.15)
