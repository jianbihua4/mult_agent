"""
多 Agent 协作推理平台 — 真实场景 Demo

场景：Java 项目代码质量评审

核心痛点：
  传统代码审查依赖单人经验，容易遗漏问题。
  多 Agent 协作通过以下流程解决：
    1. Explorer 提出代码审查策略
    2. Critic 对策略进行批判性评估
    3. Explorer 根据反馈修正
    4. Synthesizer 综合多角度意见
    5. Validator 最终合规检查

协作流程：
  链式推理: Explorer → Critic → Synthesizer
    逐步深入：策略 → 批判 → 综合
  辩论: Explorer(正方) vs Critic(反方) → Synthesizer(裁判)
    对立观点碰撞，揭示盲区
  集成: 多个 Explorer 并行分析 → Synthesizer 合并
    多角度覆盖，避免单一视角
  批判-修正循环: Explorer(生成) → [Critic, Validator](评审) → Explorer(修正)
    迭代精炼，持续提高质量

运行这个 Demo 可以直观看到：
  - 每个 Agent 的推理过程（scratchpad）
  - 批判记录（谁批了谁，打分多少）
  - 迭代修正的演进过程
  - 最终是否达成共识
"""

import asyncio
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from agent_orchestration.utils.logging import setup_logging
from agent_orchestration.core.collaborative_orchestrator import CollaborativeOrchestrator
from agent_orchestration.collaboration.agents import (
    ExplorerAgent, CriticAgent, SynthesizerAgent, ValidatorAgent,
)


async def main() -> None:
    setup_logging(level="INFO")

    print("\n" + "█" * 60)
    print("    多 Agent 协作推理平台 — 代码质量评审 Demo")
    print("█" * 60)

    orch = CollaborativeOrchestrator()

    # 注册协作 Agent 池
    orch.register(
        ExplorerAgent("Explorer-Alpha"),
        ExplorerAgent("Explorer-Beta"),   # 第二个 Explorer 用于集成模式
        CriticAgent("Critic"),
        SynthesizerAgent("Synthesizer"),
        ValidatorAgent("Validator"),
    )

    problem = "如何对 Java 项目进行全面代码质量评审？包括代码风格、安全漏洞、性能、可维护性四个维度"

    # ==================== 模式 1: 链式推理 ====================
    print("\n" + "─" * 60)
    print("  模式 1: 链式推理 (Chain of Thought)")
    print("  Explorer → Critic → Synthesizer")
    print("─" * 60)

    result1 = await orch.chain_of_thought(
        problem=problem,
        agent_order=["Explorer-Alpha", "Critic", "Synthesizer"],
    )
    orch.print_result(result1)

    # ==================== 模式 2: 辩论 ====================
    print("\n" + "─" * 60)
    print("  模式 2: 辩论 (Debate)")
    print("  Explorer(正方) vs Critic(反方) → Synthesizer(裁判)")
    print("─" * 60)

    result2 = await orch.debate(
        problem=problem,
        proponent="Explorer-Alpha",
        opponent="Critic",
        judge="Synthesizer",
        rounds=2,
    )
    orch.print_result(result2)

    # ==================== 模式 3: 集成 ====================
    print("\n" + "─" * 60)
    print("  模式 3: 集成 (Ensemble)")
    print("  Explorer-Alpha + Explorer-Beta 并行 → Synthesizer 合并")
    print("─" * 60)

    result3 = await orch.ensemble(
        problem=problem,
        workers=["Explorer-Alpha", "Explorer-Beta"],
        merger="Synthesizer",
    )
    orch.print_result(result3)

    # ==================== 模式 4: 批判-修正循环 ====================
    print("\n" + "─" * 60)
    print("  模式 4: 批判-修正循环 (Critique-Revise Loop)")
    print("  Explorer 生成 → Critic+Validator 并行评审 → Explorer 修正 → 循环直到通过")
    print("─" * 60)

    result4 = await orch.critique_revise_loop(
        problem=problem,
        generator="Explorer-Alpha",
        reviewers=["Critic", "Validator"],
        pass_threshold=6.0,
        max_iterations=3,
    )
    orch.print_result(result4)

    # ==================== 汇总报告 ====================
    print("\n" + "=" * 60)
    print("  总结报告")
    print("=" * 60)

    stats = orch.get_stats()
    print(f"\n  注册 Agent: {len(stats['registered_agents'])} 个")
    for name, role in stats["registered_agents"].items():
        print(f"    - {name} ({role})")

    print(f"\n  协作历史 ({len(stats['history'])} 次):")
    for h in stats["history"]:
        status = "[OK]" if h["consensus"] else "[NG]"
        print(f"    [{h['pattern']}] {status} | {h['duration_ms']:.0f}ms | {h['iterations']} round")

    print(f"\n  Agent 质量画像:")
    for p in stats["agent_profiles"]:
        print(
            f"    {p['name']:20s} 角色={p['role']:12s} "
            f"质量分={p['quality_score']:4.2f} "
            f"成功率={p['success_rate']:.2f} "
            f"推理步数={p['reasoning_steps']}"
        )

    print("\n" + "█" * 60)
    print("  Demo 完成 —— 4 种协作模式全部运行成功")
    print("█" * 60)


if __name__ == "__main__":
    asyncio.run(main())
