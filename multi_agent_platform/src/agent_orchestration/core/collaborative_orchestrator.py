"""协作编排器 — 管理协作 Agent 池，按指定模式编排多 Agent 协作."""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any

from .agent import BaseAgent
from ..collaboration.patterns import (
    CollaborationPattern,
    CollaborationResult,
    ChainOfThought,
    Debate,
    Ensemble,
    CritiqueReviseLoop,
)
from ..utils.logging import get_logger


class CollaborativeOrchestrator:
    """多 Agent 协作编排器 — 支持 4 种协作模式."""

    def __init__(self) -> None:
        self._agents: dict[str, BaseAgent] = {}
        self._logger = get_logger("CollabOrch")
        self._history: list[dict[str, Any]] = []

    def register(self, *agents: BaseAgent) -> None:
        """注册协作 Agent."""
        for agent in agents:
            agent.register(None, self)
            self._agents[agent.name] = agent
            self._logger.info(f"[注册] {agent.name} — 角色: {agent.capability.role}")

    # ---------- 4 种协作模式 ----------

    async def chain_of_thought(
        self, problem: str, agent_order: list[str], context: dict[str, Any] | None = None
    ) -> CollaborationResult:
        """链式推理：A→B→C 逐步深入."""
        strategy = ChainOfThought(agent_order)
        result = await strategy.run(problem, self._agents, context or {})
        self._log_result(result)
        return result

    async def debate(
        self,
        problem: str,
        proponent: str,
        opponent: str,
        judge: str,
        rounds: int = 2,
        context: dict[str, Any] | None = None,
    ) -> CollaborationResult:
        """辩论模式：正方提案→反方批判→裁判裁定."""
        strategy = Debate(proponent, opponent, judge, rounds=rounds)
        result = await strategy.run(problem, self._agents, context or {})
        self._log_result(result)
        return result

    async def ensemble(
        self,
        problem: str,
        workers: list[str],
        merger: str = "",
        context: dict[str, Any] | None = None,
    ) -> CollaborationResult:
        """集成模式：多 Agent 并行解答→合并最优."""
        strategy = Ensemble(workers, merger)
        result = await strategy.run(problem, self._agents, context or {})
        self._log_result(result)
        return result

    async def critique_revise_loop(
        self,
        problem: str,
        generator: str,
        reviewers: list[str],
        pass_threshold: float = 6.0,
        max_iterations: int = 3,
        context: dict[str, Any] | None = None,
    ) -> CollaborationResult:
        """批判-修正循环：生成→评审→修正→直到通过."""
        strategy = CritiqueReviseLoop(generator, reviewers, pass_threshold, max_iterations=max_iterations)
        result = await strategy.run(problem, self._agents, context or {})
        self._log_result(result)
        return result

    # ---------- 辅助 ----------

    def _log_result(self, result: CollaborationResult) -> None:
        self._history.append({
            "pattern": result.pattern,
            "problem": result.problem[:80],
            "duration_ms": result.duration_ms,
            "consensus": result.consensus,
            "iterations": result.iterations,
            "agents": result.agents_involved,
            "timestamp": time.time(),
        })
        self._logger.info(
            f"[{result.pattern}] 耗时 {result.duration_ms:.0f}ms, "
            f"迭代 {result.iterations} 轮, "
            f"共识={result.consensus}, "
            f"参与={result.agents_involved}"
        )

    def print_result(self, result: CollaborationResult) -> None:
        """打印可读的协作结果."""
        print(f"\n{'=' * 60}")
        print(f"  协作模式: {result.pattern}")
        print(f"  问题: {result.problem[:100]}")
        print(f"  耗时: {result.duration_ms:.0f}ms | 迭代: {result.iterations} | 达成共识: {result.consensus}")
        print(f"  参与 Agent: {result.agents_involved}")
        print(f"{'=' * 60}")

        print("\n  [推理链]:")
        for step in result.reasoning_trace:
            role = step.get("role", step.get("step", "?"))
            agent = step.get("agent", "system")
            content = step.get("content", step.get("thought", ""))
            if isinstance(content, dict):
                content = json.dumps(content, ensure_ascii=False)
            content = str(content)[:120]
            print(f"    [{role}] {agent}: {content}")

        if result.critiques:
            print(f"\n  [批判记录] ({len(result.critiques)} 条):")
            for c in result.critiques:
                print(f"    - 评分: {c.get('score')}, 弱点: {c.get('weaknesses', [])}")

        print(f"\n  [最终结论]:\n    {json.dumps(result.final_answer, ensure_ascii=False, indent=4)[:500]}")

    def get_stats(self) -> dict[str, Any]:
        return {
            "registered_agents": {a.name: a.capability.role for a in self._agents.values()},
            "agent_profiles": [a.get_stats() for a in self._agents.values()],
            "history": self._history[-10:],
        }
