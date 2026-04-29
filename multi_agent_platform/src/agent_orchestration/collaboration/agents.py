"""协作 Agent — 探索者、批判者、综合者、验证者."""

from __future__ import annotations

import random
from typing import Any

from ..core.agent import BaseAgent, AgentCapability, Thought, Critique


class ExplorerAgent(BaseAgent):
    """探索者 Agent — 提出多种解决方案、发散思考."""

    def __init__(self, name: str = "Explorer") -> None:
        capability = AgentCapability(
            role="explorer",
            expertise=["brainstorming", "solution_proposal", "divergent_thinking"],
            max_concurrent=2,
        )
        super().__init__(name=name, agent_type="explorer", capability=capability)

    async def _reason(self, step: int, problem: str, context: dict[str, Any]) -> Thought:
        await self._simulate(0.2)
        solutions = self._generate_solutions(problem, context)
        return Thought(
            step=step,
            content=solutions,
            confidence=round(random.uniform(0.5, 0.9), 2),
            evidence=[f"方案{i + 1}" for i in range(len(solutions.split("\n"))) if solutions],
        )

    async def _evaluate(self, target_name: str, output: dict[str, Any], context: dict[str, Any]) -> Critique:
        await self._simulate(0.1)
        content = output.get("content", str(output))
        return Critique(
            target_agent=target_name,
            strengths=["思路有创新性"],
            weaknesses=["可能需要更多约束条件"],
            risk_level="medium",
            suggestion="建议补充边界情况分析",
            score=round(random.uniform(5, 8), 1),
        )

    async def _improve(self, original: dict[str, Any], feedback: list[Critique], context: dict[str, Any]) -> dict[str, Any]:
        await self._simulate(0.15)
        content = original.get("content", "")
        # 根据反馈补充内容
        for f in feedback:
            if f.suggestion:
                content += f"\n[修正] {f.suggestion}"
        return {"content": content, "confidence": original.get("confidence", 0.7)}

    async def execute(self, task: Any) -> Any:
        from ..core.task import TaskResult
        await self._simulate(0.15)
        return TaskResult(task_id=task.id, success=True, agent_id=self.id, data={"explored": True})

    def _generate_solutions(self, problem: str, context: dict[str, Any]) -> str:
        """生成多条解题路径."""
        if "代码" in problem or "code" in problem.lower():
            return (
                "方案1: 静态分析 — 扫描代码结构、圈复杂度、命名规范\n"
                "方案2: 动态测试 — 运行测试套件，计算覆盖率\n"
                "方案3: 人工审查 — 关键模块逐行 Review\n"
                "方案4: AI 辅助 — LLM 自动识别 Bad Smell 并建议重构"
            )
        if "安全" in problem or "漏洞" in problem:
            return (
                "方案1: SAST 静态应用安全测试\n"
                "方案2: 依赖扫描 — 检查第三方库已知漏洞\n"
                "方案3: 运行时行为分析 — 沙箱执行并监测"
            )
        return (
            "方案1: 数据驱动分析 — 从历史数据挖掘规律\n"
            "方案2: 专家系统 — 基于规则引擎判断\n"
            "方案3: 集成模型 — 结合多方法加权决策"
        )

    async def _simulate(self, duration: float) -> None:
        import asyncio
        await asyncio.sleep(duration)


class CriticAgent(BaseAgent):
    """批判者 Agent — 找漏洞、挑毛病、评估风险."""

    def __init__(self, name: str = "Critic") -> None:
        capability = AgentCapability(
            role="critic",
            expertise=["risk_assessment", "edge_case_detection", "quality_review"],
            max_concurrent=3,
        )
        super().__init__(name=name, agent_type="critic", capability=capability)

    async def _reason(self, step: int, problem: str, context: dict[str, Any]) -> Thought:
        await self._simulate(0.15)
        flaws: list[str] = []
        if "代码" in problem or "code" in problem.lower():
            flaws = ["缺少异常处理", "可能存在空指针", "未考虑并发安全", "日志不足"]
        else:
            flaws = ["假设条件未充分验证", "缺少量化指标", "未覆盖边缘场景"]

        return Thought(
            step=step,
            content=f"发现 {len(flaws)} 个潜在问题:\n" + "\n".join(f"- {f}" for f in flaws),
            confidence=round(random.uniform(0.7, 0.95), 2),
            evidence=flaws,
        )

    async def _evaluate(self, target_name: str, output: dict[str, Any], context: dict[str, Any]) -> Critique:
        await self._simulate(0.1)
        content = str(output.get("content", output.get("solution", str(output))))
        strengths: list[str] = []
        weaknesses: list[str] = []

        if len(content) > 100:
            strengths.append("内容详实")
            weaknesses.append("可能过于冗长，核心不突出")
        else:
            weaknesses.append("内容简短，可能遗漏细节")

        if "方案" in content or "solution" in content.lower():
            strengths.append("提出了具体方案")
        else:
            weaknesses.append("缺乏可操作方案")

        weaknesses.append("未提供量化评估标准")
        weaknesses.append("未讨论失败回滚策略")

        score = max(2, min(9, 8 - len(weaknesses) * 0.8 + len(strengths) * 0.5))
        return Critique(
            target_agent=target_name,
            strengths=strengths,
            weaknesses=weaknesses,
            risk_level="high" if len(weaknesses) > 3 else "medium",
            suggestion="建议补充量化指标和失败处理方案",
            score=round(score, 1),
        )

    async def _improve(self, original: dict[str, Any], feedback: list[Critique], context: dict[str, Any]) -> dict[str, Any]:
        return original

    async def execute(self, task: Any) -> Any:
        from ..core.task import TaskResult
        await self._simulate(0.1)
        return TaskResult(task_id=task.id, success=True, agent_id=self.id, data={"critiqued": True})

    async def _simulate(self, duration: float) -> None:
        import asyncio
        await asyncio.sleep(duration)


class SynthesizerAgent(BaseAgent):
    """综合者 Agent — 合并多个观点、去重去噪、输出最终结论."""

    def __init__(self, name: str = "Synthesizer") -> None:
        capability = AgentCapability(
            role="synthesizer",
            expertise=["conflict_resolution", "consensus_building", "summary"],
            max_concurrent=2,
        )
        super().__init__(name=name, agent_type="synthesizer", capability=capability)

    async def _reason(self, step: int, problem: str, context: dict[str, Any]) -> Thought:
        await self._simulate(0.2)
        answers = context.get("answers", {})
        summary_parts: list[str] = []
        for name, ans in answers.items():
            c = ans.get("content", str(ans))
            conf = ans.get("confidence", 0)
            summary_parts.append(f"- {name}(置信度{conf:.0%}): {c[:80]}...")

        merged = "综合结论:\n" + "\n".join(summary_parts) if summary_parts else "缺少足够的输入进行综合"
        return Thought(step=step, content=merged, confidence=0.85)

    async def _evaluate(self, target_name: str, output: dict[str, Any], context: dict[str, Any]) -> Critique:
        await self._simulate(0.1)
        return Critique(
            target_agent=target_name,
            strengths=["多方观点融合"],
            weaknesses=["可能损失了一些细节"],
            risk_level="low",
            suggestion="总结到位",
            score=round(random.uniform(7, 9), 1),
        )

    async def _improve(self, original: dict[str, Any], feedback: list[Critique], context: dict[str, Any]) -> dict[str, Any]:
        await self._simulate(0.1)
        content = original.get("content", "")
        return {"content": content + "\n\n[补充说明] 以上结论基于多 Agent 综合意见，建议结合实际情况判断。", "confidence": 0.9}

    async def execute(self, task: Any) -> Any:
        from ..core.task import TaskResult
        await self._simulate(0.1)
        return TaskResult(task_id=task.id, success=True, agent_id=self.id, data={"synthesized": True})

    async def _simulate(self, duration: float) -> None:
        import asyncio
        await asyncio.sleep(duration)


class ValidatorAgent(BaseAgent):
    """验证者 Agent — 最终质量把关、合规检查."""

    def __init__(self, name: str = "Validator") -> None:
        capability = AgentCapability(
            role="validator",
            expertise=["compliance_check", "quality_gate", "acceptance_testing"],
            max_concurrent=3,
        )
        super().__init__(name=name, agent_type="validator", capability=capability)

    async def _reason(self, step: int, problem: str, context: dict[str, Any]) -> Thought:
        await self._simulate(0.15)
        checks = [
            "完整性检查: 是否回答了原始问题 — ✓",
            "一致性检查: 前后逻辑是否自洽 — ✓",
            "可操作性: 方案是否可落地执行 — △",
            "风险评估: 是否包含风险预案 — ✗",
        ]
        passed = sum(1 for c in checks if "✓" in c)
        return Thought(
            step=step, content="\n".join(checks),
            confidence=passed / len(checks), evidence=checks,
        )

    async def _evaluate(self, target_name: str, output: dict[str, Any], context: dict[str, Any]) -> Critique:
        await self._simulate(0.1)
        return Critique(
            target_agent=target_name,
            strengths=["输出结构化", "覆盖主要维度"],
            weaknesses=["风险评估不足", "缺少量化指标"],
            risk_level="medium",
            suggestion="补充量化指标和风险预案后可通过",
            score=round(random.uniform(5.5, 7.5), 1),
        )

    async def _improve(self, original: dict[str, Any], feedback: list[Critique], context: dict[str, Any]) -> dict[str, Any]:
        return original

    async def execute(self, task: Any) -> Any:
        from ..core.task import TaskResult
        await self._simulate(0.1)
        return TaskResult(task_id=task.id, success=True, agent_id=self.id, data={"validated": True})

    async def _simulate(self, duration: float) -> None:
        import asyncio
        await asyncio.sleep(duration)
