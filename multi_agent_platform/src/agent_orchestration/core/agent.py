"""基础 Agent — 具备推理、批判、修正能力的智能体基类."""

from __future__ import annotations

import asyncio
import json
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .enums import AgentStatus


@dataclass
class Thought:
    """一次推理记录 — Agent 的思考过程."""

    step: int
    content: str
    confidence: float = 0.5
    evidence: list[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class Critique:
    """批判反馈 — 对另一个 Agent 产出的评价."""

    target_agent: str
    strengths: list[str] = field(default_factory=list)
    weaknesses: list[str] = field(default_factory=list)
    risk_level: str = "low"  # low / medium / high
    suggestion: str = ""
    score: float = 0.0  # 0-10
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())


@dataclass
class AgentCapability:
    """Agent 能力画像."""

    role: str = "general"
    expertise: list[str] = field(default_factory=list)
    max_concurrent: int = 3
    supported_priorities: list[int] = field(default_factory=lambda: [0, 1, 2, 3])
    # 运行时质量画像
    success_rate: float = 1.0
    avg_latency_ms: float = 0.0
    quality_score: float = 8.0  # 0-10, 由下游反馈累积
    total_evaluations: int = 0


class BaseAgent(ABC):
    """具备推理链、批判、修正能力的智能体基类."""

    def __init__(
        self,
        name: str,
        agent_type: str = "base",
        capability: AgentCapability | None = None,
    ) -> None:
        self.id: str = uuid.uuid4().hex
        self.name = name
        self.agent_type = agent_type
        self.capability = capability or AgentCapability()
        self.status = AgentStatus.INITIALIZING

        # 协作核心能力
        self.scratchpad: list[Thought] = []         # 私有草稿本：记录推理链
        self.shared_context: dict[str, Any] = {}     # 共享上下文：协作全局信息
        self.peer_reviews: dict[str, list[Critique]] = {}  # 对其他 Agent 的评审记录
        self.feedback_received: list[Critique] = []   # 收到的反馈

        self._message_bus: Any = None
        self._orchestrator: Any = None
        self._current_tasks: dict[str, Any] = {}
        self._stats = {"tasks_completed": 0, "tasks_failed": 0, "total_duration_ms": 0.0}
        self._created_at = datetime.now().isoformat()

    def register(self, message_bus: Any, orchestrator: Any) -> None:
        self._message_bus = message_bus
        self._orchestrator = orchestrator
        self.status = AgentStatus.IDLE

    # ---------- 推理与协作 API ----------

    async def think(
        self, problem: str, context: dict[str, Any] | None = None
    ) -> Thought:
        """推理一步：分析问题，产出思考."""
        step = len(self.scratchpad) + 1
        thought = await self._reason(step, problem, context or {})
        self.scratchpad.append(thought)
        return thought

    async def critique(
        self, target_name: str, target_output: dict[str, Any], context: dict[str, Any]
    ) -> Critique:
        """批判/评审另一个 Agent 的产出."""
        review = await self._evaluate(target_name, target_output, context)
        self.peer_reviews.setdefault(target_name, []).append(review)
        return review

    async def revise(
        self,
        original: dict[str, Any],
        feedback: list[Critique],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        """根据反馈修正自己的产出."""
        return await self._improve(original, feedback, context)

    async def receive_feedback(self, critique: Critique) -> None:
        """接收来自其他 Agent 的反馈."""
        self.feedback_received.append(critique)
        # 更新质量评分：指数移动平均
        n = self.capability.total_evaluations + 1
        self.capability.total_evaluations = n
        self.capability.quality_score = (
            self.capability.quality_score * (n - 1) / n
            + critique.score / n
        )

    # ---------- 子类覆写点 ----------

    @abstractmethod
    async def _reason(
        self, step: int, problem: str, context: dict[str, Any]
    ) -> Thought:
        """执行一步推理 — 子类实现."""
        ...

    @abstractmethod
    async def _evaluate(
        self, target_name: str, output: dict[str, Any], context: dict[str, Any]
    ) -> Critique:
        """评审他人产出 — 子类实现."""
        ...

    @abstractmethod
    async def _improve(
        self,
        original: dict[str, Any],
        feedback: list[Critique],
        context: dict[str, Any],
    ) -> dict[str, Any]:
        """根据反馈改进 — 子类实现."""
        ...

    @abstractmethod
    async def execute(self, task: Any) -> Any:
        """执行具体任务 — 子类实现."""
        ...

    # ---------- 任务执行管道 ----------

    async def handle_message(self, message: Any) -> None:
        pass

    async def start(self) -> None:
        self.status = AgentStatus.IDLE

    async def shutdown(self) -> None:
        self.status = AgentStatus.OFFLINE

    def can_handle(self, task: Any) -> bool:
        return (
            self.status != AgentStatus.OFFLINE
            and len(self._current_tasks) < self.capability.max_concurrent
        )

    async def assign_task(self, task: Any) -> bool:
        if not self.can_handle(task):
            return False
        self._current_tasks[task.id] = task
        task.assigned_agent = self.id
        if len(self._current_tasks) >= self.capability.max_concurrent:
            self.status = AgentStatus.BUSY
        return True

    async def run_task(self, task: Any) -> Any:
        from .task import TaskResult

        task.mark_running()
        self.status = AgentStatus.BUSY
        start = asyncio.get_event_loop().time()
        try:
            result = await asyncio.wait_for(self.execute(task), timeout=task.timeout)
            task.mark_completed(result.data)
            self._stats["tasks_completed"] += 1
            success = True
        except asyncio.TimeoutError:
            task.mark_failed("timeout")
            result = TaskResult(task_id=task.id, success=False, error="Timeout", agent_id=self.id)
            self._stats["tasks_failed"] += 1
            success = False
        except Exception as e:
            task.mark_failed(str(e))
            result = TaskResult(task_id=task.id, success=False, error=str(e), agent_id=self.id)
            self._stats["tasks_failed"] += 1
            success = False

        end = asyncio.get_event_loop().time()
        result.duration_ms = (end - start) * 1000
        self._stats["total_duration_ms"] += result.duration_ms

        # 更新能力画像
        total = self._stats["tasks_completed"] + self._stats["tasks_failed"]
        if total > 0:
            self.capability.success_rate = self._stats["tasks_completed"] / total
            self.capability.avg_latency_ms = self._stats["total_duration_ms"] / total

        self._current_tasks.pop(task.id, None)
        if len(self._current_tasks) < self.capability.max_concurrent:
            self.status = AgentStatus.IDLE
        return result

    def dump_scratchpad(self) -> list[dict[str, Any]]:
        return [
            {"step": t.step, "content": t.content, "confidence": t.confidence}
            for t in self.scratchpad
        ]

    def get_stats(self) -> dict[str, Any]:
        return {
            "agent_id": self.id,
            "name": self.name,
            "role": self.capability.role,
            "expertise": self.capability.expertise,
            "status": self.status.value,
            "quality_score": round(self.capability.quality_score, 2),
            "success_rate": round(self.capability.success_rate, 2),
            "avg_latency_ms": round(self.capability.avg_latency_ms, 1),
            **self._stats,
            "current_load": len(self._current_tasks),
            "reasoning_steps": len(self.scratchpad),
        }
