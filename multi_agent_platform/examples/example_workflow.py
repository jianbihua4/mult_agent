"""示例 — 演示多 Agent 任务编排."""

import asyncio
import json

from agent_orchestration.core.orchestrator import Orchestrator
from agent_orchestration.core.task import Task
from agent_orchestration.core.workflow import Workflow, WorkflowNode
from agent_orchestration.core.enums import Priority
from agent_orchestration.state.store import StateStore
from agent_orchestration.utils.logging import setup_logging

from agent_orchestration.agents.data_agent import DataAgent
from agent_orchestration.agents.analysis_agent import AnalysisAgent
from agent_orchestration.agents.decision_agent import DecisionAgent
from agent_orchestration.agents.executor_agent import ExecutorAgent


async def main() -> None:
    setup_logging(level="INFO")

    state_store = StateStore()
    orchestrator = Orchestrator(state_store=state_store)

    # 注册 Agent 池（同类型多实例支持负载均衡）
    orchestrator.register_agents(
        DataAgent("data-1"),
        DataAgent("data-2"),
        AnalysisAgent("analysis-1"),
        DecisionAgent("decision-1"),
        ExecutorAgent("executor-1"),
    )

    # 定义工作流 DAG
    workflow = Workflow(
        name="ETL-Pipeline",
        description="Extract → Transform → Load 数据流水线",
        global_config={"env": "production"},
    )
    workflow.add_node(
        WorkflowNode("extract_sales", "data.fetch", "data",
                     config={"source": "sales_db", "count": 100000})
    )
    workflow.add_node(
        WorkflowNode("extract_users", "data.fetch", "data",
                     config={"source": "users_db", "count": 50000})
    )
    workflow.add_node(
        WorkflowNode("clean_and_merge", "data.transform", "data",
                     depends_on=["extract_sales", "extract_users"])
    )
    workflow.add_node(
        WorkflowNode("run_statistics", "analysis.statistical", "analysis",
                     depends_on=["clean_and_merge"])
    )
    workflow.add_node(
        WorkflowNode("find_patterns", "analysis.pattern", "analysis",
                     depends_on=["clean_and_merge"])
    )
    workflow.add_node(
        WorkflowNode("evaluate_quality", "decision.evaluate", "decision",
                     depends_on=["run_statistics", "find_patterns"])
    )
    workflow.add_node(
        WorkflowNode("save_report", "exec.file_write", "executor",
                     depends_on=["evaluate_quality"])
    )
    workflow.add_node(
        WorkflowNode("send_alert", "exec.notify", "executor",
                     depends_on=["evaluate_quality"])
    )

    orchestrator.register_workflow(workflow)

    # 提交独立任务
    await orchestrator.submit_task(
        Task(name="Pre-warm Cache", task_type="data.fetch",
             priority=Priority.LOW,
             payload={"source": "cache", "count": 100})
    )

    # 提交工作流
    run_id = await orchestrator.submit_workflow(workflow)
    print(f"Workflow started: {run_id[:20]}...")

    # 启动引擎
    dispatch_task = asyncio.create_task(orchestrator.start())

    # 等待完成（队列空 + 所有 Agent 空闲）
    for _ in range(100):
        pending = await orchestrator.get_pending_count()
        busy = any(
            a.status.value == "busy" for a in orchestrator._agents.values()
        )
        if pending == 0 and not busy:
            break
        await asyncio.sleep(0.2)

    await orchestrator.stop()
    dispatch_task.cancel()

    # 输出统计
    stats = orchestrator.get_stats()
    stats["pending_tasks"] = await orchestrator.get_pending_count()
    print("\n" + "=" * 50)
    print("ORCHESTRATION RESULTS")
    print("=" * 50)
    for agent_stat in stats.get("agent_stats", []):
        print(f"  {agent_stat['name']}: "
              f"done={agent_stat['tasks_completed']}, "
              f"failed={agent_stat['tasks_failed']}, "
              f"total_ms={agent_stat['total_duration_ms']:.0f}")
    print(f"\nTotal tasks completed: {stats['total_tasks_completed']}")
    print(f"Total tasks failed:    {stats['total_tasks_failed']}")
    print(f"Active workflows:      {stats['active_workflows']}")
    print(f"Uptime:                {stats['uptime_seconds']}s")


if __name__ == "__main__":
    asyncio.run(main())
