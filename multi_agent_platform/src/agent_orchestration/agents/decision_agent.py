"""决策 Agent — 负责规则评估、多因子决策、工作流分支."""

from __future__ import annotations

from typing import Any

from ..core.agent import BaseAgent, AgentCapability
from ..core.task import Task, TaskResult
from ..utils.logging import get_logger


class DecisionAgent(BaseAgent):
    """决策智能体：根据上游结果做多因子评估与路径选择."""

    def __init__(self, name: str = "DecisionAgent") -> None:
        capability = AgentCapability(
            task_types=["decision.evaluate", "decision.rank", "decision.route"],
            max_concurrent=2,
        )
        super().__init__(name=name, agent_type="decision", capability=capability)
        self._logger = get_logger(f"DecisionAgent.{name}")

    async def execute(self, task: Task) -> TaskResult:
        self._logger.info(f"Deciding: {task.name}")
        result = TaskResult(task_id=task.id, success=True, agent_id=self.id)

        if task.task_type == "decision.evaluate":
            result.data = await self._evaluate(task.payload)
        elif task.task_type == "decision.rank":
            result.data = await self._rank(task.payload)
        elif task.task_type == "decision.route":
            result.data = await self._route(task.payload)
        else:
            result.data = {"message": f"Unknown decision type: {task.task_type}"}

        return result

    async def _evaluate(self, payload: dict[str, Any]) -> dict[str, Any]:
        await self._simulate_work(0.2)
        rules = payload.get("rules", [])
        context = payload.get("context", {})
        passed = sum(1 for r in rules if self._check_rule(r, context))
        return {
            "action": "evaluate",
            "total_rules": len(rules),
            "passed": passed,
            "failed": len(rules) - passed,
            "decision": "proceed" if passed >= len(rules) * 0.7 else "reject",
        }

    async def _rank(self, payload: dict[str, Any]) -> dict[str, Any]:
        await self._simulate_work(0.2)
        candidates = payload.get("candidates", [])
        criteria = payload.get("criteria", {})
        ranked = sorted(
            range(len(candidates)),
            key=lambda i: sum(
                candidates[i].get(k, 0) * v for k, v in criteria.items()
            ),
            reverse=True,
        )
        return {
            "action": "rank",
            "ranking": ranked,
            "best_candidate": candidates[ranked[0]] if ranked else None,
        }

    async def _route(self, payload: dict[str, Any]) -> dict[str, Any]:
        await self._simulate_work(0.1)
        conditions = payload.get("conditions", {})
        # 返回路由路径
        selected = "default"
        if conditions.get("high_risk", False):
            selected = "risk_mitigation"
        elif conditions.get("priority", 0) >= 2:
            selected = "fast_track"
        return {"action": "route", "selected_path": selected}

    def _check_rule(self, rule: dict[str, Any], context: dict[str, Any]) -> bool:
        field = rule.get("field", "")
        operator = rule.get("operator", "==")
        value = rule.get("value")
        actual = context.get(field)
        if operator == "==":
            return actual == value
        elif operator == ">":
            return (actual or 0) > value
        elif operator == "<":
            return (actual or 0) < value
        elif operator == "in":
            return actual in (value or [])
        return True

    async def _simulate_work(self, duration: float) -> None:
        import asyncio
        await asyncio.sleep(duration)
