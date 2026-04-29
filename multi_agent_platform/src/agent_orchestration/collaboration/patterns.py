"""协作模式 — 多 Agent 之间不同协作范式."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from ..core.agent import BaseAgent, Thought, Critique
from ..utils.logging import get_logger


@dataclass
class CollaborationResult:
    """一次协作的完整输出."""

    pattern: str
    problem: str
    final_answer: dict[str, Any]
    agents_involved: list[str]
    reasoning_trace: list[dict[str, Any]] = field(default_factory=list)
    critiques: list[dict[str, Any]] = field(default_factory=list)
    iterations: int = 0
    duration_ms: float = 0.0
    consensus: bool = False


class CollaborationPattern(ABC):
    """协作模式基类."""

    def __init__(self, max_iterations: int = 3, logger_name: str = "Collab") -> None:
        self.max_iterations = max_iterations
        self._logger = get_logger(logger_name)

    @abstractmethod
    async def run(
        self,
        problem: str,
        agents: dict[str, BaseAgent],
        context: dict[str, Any],
    ) -> CollaborationResult:
        """执行协作 — 各模式自行实现."""
        ...


class ChainOfThought(CollaborationPattern):
    """链式推理模式：Agent 依次推理，每人基于前一人的产出深入一步.

    A 分析 → B 基于 A 深入 → C 基于 B 深入 → ... → 最终综合.
    """

    def __init__(self, agent_order: list[str], **kwargs: Any) -> None:
        super().__init__(logger_name="ChainOfThought", **kwargs)
        self.agent_order = agent_order

    async def run(
        self,
        problem: str,
        agents: dict[str, BaseAgent],
        context: dict[str, Any],
    ) -> CollaborationResult:
        trace: list[dict[str, Any]] = []
        current_context = {**context, "problem": problem}
        involved: list[str] = []

        start = time.time()
        for idx, name in enumerate(self.agent_order):
            agent = agents.get(name)
            if not agent:
                continue
            involved.append(name)

            # 当前 Agent 推理
            thought = await agent.think(
                f"基于前面的分析继续深入 — 原始问题: {problem}",
                current_context,
            )
            trace.append({
                "step": idx + 1,
                "agent": name,
                "thought": thought.content,
                "confidence": thought.confidence,
            })
            # 融入上下文传给下一步
            current_context[f"step_{idx + 1}_{name}"] = thought.content

        end = time.time()
        return CollaborationResult(
            pattern="chain_of_thought",
            problem=problem,
            final_answer={"chain": current_context, "conclusion": trace[-1]["thought"] if trace else ""},
            agents_involved=involved,
            reasoning_trace=trace,
            iterations=len(trace),
            duration_ms=(end - start) * 1000,
        )


class Debate(CollaborationPattern):
    """辩论模式：正方提出方案 → 反方批判 → 裁判裁定.

    通常 3 个 Agent: proponent, opponent, judge.
    """

    def __init__(
        self,
        proponent: str,
        opponent: str,
        judge: str,
        rounds: int = 2,
        **kwargs: Any,
    ) -> None:
        super().__init__(logger_name="Debate", **kwargs)
        self.proponent = proponent
        self.opponent = opponent
        self.judge = judge
        self.rounds = rounds

    async def run(
        self,
        problem: str,
        agents: dict[str, BaseAgent],
        context: dict[str, Any],
    ) -> CollaborationResult:
        prop = agents.get(self.proponent)
        opp = agents.get(self.opponent)
        judge = agents.get(self.judge)
        if not all([prop, opp, judge]):
            return CollaborationResult(
                pattern="debate", problem=problem,
                final_answer={}, agents_involved=[],
            )

        trace: list[dict[str, Any]] = []
        critiques: list[dict[str, Any]] = []
        shared = {**context, "problem": problem}

        start = time.time()
        # 正方提案
        proposal_thought = await prop.think(f"请提出针对此问题的解决方案", shared)
        proposal = {"agent": self.proponent, "solution": proposal_thought.content}
        trace.append({"role": "proposer", "agent": self.proponent, "content": proposal_thought.content})
        shared["proposal"] = proposal_thought.content

        for r in range(self.rounds):
            # 反方批判
            crit = await opp.critique(
                self.proponent,
                proposal,
                {**shared, "round": r + 1},
            )
            critiques.append({
                "round": r + 1, "critic": self.opponent,
                "target": self.proponent,
                "strengths": crit.strengths,
                "weaknesses": crit.weaknesses,
                "score": crit.score,
            })
            trace.append({"role": "critic", "agent": self.opponent, "content": crit.weaknesses})

            # 正方根据批判修正
            revised = await prop.revise(proposal, [crit], shared)
            proposal = revised
            shared["proposal"] = proposal.get("solution", str(proposal))
            trace.append({"role": "revised", "agent": self.proponent, "content": shared["proposal"]})

        # 裁判裁定
        judge_crit = await judge.critique(
            self.proponent,
            proposal,
            shared,
        )
        verdict = {
            "score": judge_crit.score,
            "verdict": "通过" if judge_crit.score >= 6 else "不通过",
            "final_suggestion": judge_crit.suggestion,
        }
        trace.append({"role": "judge", "agent": self.judge, "content": verdict})

        end = time.time()
        return CollaborationResult(
            pattern="debate",
            problem=problem,
            final_answer={"proposal": proposal, "verdict": verdict},
            agents_involved=[self.proponent, self.opponent, self.judge],
            reasoning_trace=trace,
            critiques=critiques,
            iterations=self.rounds,
            duration_ms=(end - start) * 1000,
            consensus=judge_crit.score >= 6,
        )


class Ensemble(CollaborationPattern):
    """集成模式：多个 Agent 并行解答同一问题 → 投票/加权合并."""

    def __init__(self, workers: list[str], merger: str, **kwargs: Any) -> None:
        super().__init__(logger_name="Ensemble", **kwargs)
        self.workers = workers
        self.merger = merger

    async def run(
        self,
        problem: str,
        agents: dict[str, BaseAgent],
        context: dict[str, Any],
    ) -> CollaborationResult:
        start = time.time()

        # 并行推理
        async def worker_think(name: str) -> tuple[str, Thought]:
            agent = agents.get(name)
            if not agent:
                return name, Thought(step=0, content="", confidence=0)
            thought = await agent.think(problem, context)
            return name, thought

        results = await asyncio.gather(
            *[worker_think(w) for w in self.workers]
        )

        trace: list[dict[str, Any]] = []
        answers: dict[str, dict[str, Any]] = {}
        for name, thought in results:
            trace.append({"agent": name, "thought": thought.content, "confidence": thought.confidence})
            answers[name] = {"content": thought.content, "confidence": thought.confidence}

        # 合并 Agent 综合所有答案
        merger_agent = agents.get(self.merger)
        if merger_agent:
            merge_thought = await merger_agent.think(
                f"请综合以下 {len(answers)} 个答案，取最优:",
                {"answers": answers, **context},
            )
            trace.append({"role": "merger", "agent": self.merger, "content": merge_thought.content})
            final = {"synthesized": merge_thought.content, "sources": answers}
        else:
            # 无合并者时投票选最高置信度
            best = max(answers.items(), key=lambda x: x[1]["confidence"])
            final = {"winner": best[0], "answer": best[1]["content"]}

        end = time.time()
        return CollaborationResult(
            pattern="ensemble",
            problem=problem,
            final_answer=final,
            agents_involved=self.workers + ([self.merger] if self.merger in agents else []),
            reasoning_trace=trace,
            iterations=1,
            duration_ms=(end - start) * 1000,
            consensus=len(answers) >= 2,
        )


class CritiqueReviseLoop(CollaborationPattern):
    """批判-修正循环：生成者产出 → 评审者批判 → 生成者修正 → 循环直到通过.

    这是最体现"多 Agent 协作提高质量"的模式.
    """

    def __init__(
        self,
        generator: str,
        reviewers: list[str],
        pass_threshold: float = 6.0,
        **kwargs: Any,
    ) -> None:
        super().__init__(logger_name="CritiqueReviseLoop", **kwargs)
        self.generator = generator
        self.reviewers = reviewers
        self.pass_threshold = pass_threshold

    async def run(
        self,
        problem: str,
        agents: dict[str, BaseAgent],
        context: dict[str, Any],
    ) -> CollaborationResult:
        gen = agents.get(self.generator)
        if not gen:
            return CollaborationResult(pattern="critique_revise", problem=problem, final_answer={}, agents_involved=[])

        trace: list[dict[str, Any]] = []
        all_critiques: list[dict[str, Any]] = []
        shared = {**context, "problem": problem}

        start = time.time()
        # 首次生成
        thought = await gen.think(problem, shared)
        current_output = {"content": thought.content, "confidence": thought.confidence}
        trace.append({"step": 0, "role": "generate", "agent": self.generator, "content": thought.content})

        for iteration in range(self.max_iterations):
            # 所有评审者并行批判
            async def review_one(reviewer_name: str) -> Critique:
                reviewer = agents.get(reviewer_name)
                if not reviewer:
                    return Critique(target_agent=self.generator, score=10)
                return await reviewer.critique(self.generator, current_output, shared)

            critiques_list = await asyncio.gather(
                *[review_one(r) for r in self.reviewers]
            )

            round_critiques: list[dict[str, Any]] = []
            avg_score = 0.0
            for reviewer_name, c in zip(self.reviewers, critiques_list):
                round_critiques.append({
                    "reviewer": reviewer_name,
                    "score": c.score,
                    "strengths": c.strengths,
                    "weaknesses": c.weaknesses,
                    "suggestion": c.suggestion,
                })
                # 通知生成者接收到反馈
                await gen.receive_feedback(c)
                avg_score += c.score

            avg_score /= len(critiques_list) if critiques_list else 1
            all_critiques.extend(round_critiques)
            trace.append({
                "step": iteration + 1,
                "role": "critique_round",
                "avg_score": round(avg_score, 2),
                "critiques": round_critiques,
            })

            # 判断是否通过
            if avg_score >= self.pass_threshold:
                trace.append({"step": iteration + 1, "role": "pass", "msg": f"评分 {avg_score:.2f} >= 阈值 {self.pass_threshold}，通过"})
                break

            # 修正
            current_output = await gen.revise(current_output, critiques_list, shared)
            trace.append({
                "step": iteration + 1,
                "role": "revise",
                "agent": self.generator,
                "content": current_output.get("content", str(current_output)),
            })

        end = time.time()
        return CollaborationResult(
            pattern="critique_revise_loop",
            problem=problem,
            final_answer={"final_output": current_output, "iterations": iteration + 1},
            agents_involved=[self.generator] + self.reviewers,
            reasoning_trace=trace,
            critiques=all_critiques,
            iterations=iteration + 1,
            duration_ms=(end - start) * 1000,
            consensus=avg_score >= self.pass_threshold,
        )
