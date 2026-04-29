"""CLI 入口 — agent-orch 命令行工具."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from .core.enums import Priority
from .core.task import Task
from .core.workflow import Workflow, WorkflowNode
from .core.orchestrator import Orchestrator
from .state.store import StateStore
from .utils.logging import setup_logging, get_logger

from .agents.data_agent import DataAgent
from .agents.analysis_agent import AnalysisAgent
from .agents.decision_agent import DecisionAgent
from .agents.executor_agent import ExecutorAgent


async def _run_example(args: argparse.Namespace) -> None:
    """运行示例工作流."""
    setup_logging(level=args.log_level, log_file=args.log_file)
    logger = get_logger("CLI")

    state_store = StateStore(base_path=args.state_dir)
    orchestrator = Orchestrator(state_store=state_store)

    # 注册 Agent 池
    data_agent = DataAgent("data-1")
    data_agent2 = DataAgent("data-2")  # 同类型多实例，负载均衡
    analysis_agent = AnalysisAgent("analysis-1")
    decision_agent = DecisionAgent("decision-1")
    executor_agent = ExecutorAgent("executor-1")

    orchestrator.register_agents(
        data_agent, data_agent2, analysis_agent, decision_agent, executor_agent
    )

    # 注册示例并行任务
    tasks = [
        Task(
            name="Fetch-User-Data",
            task_type="data.fetch",
            priority=Priority.HIGH,
            payload={"source": "user_db", "count": 5000, "schema": ["id", "name", "email"]},
        ),
        Task(
            name="Fetch-Order-Data",
            task_type="data.fetch",
            priority=Priority.HIGH,
            payload={"source": "order_db", "count": 12000, "schema": ["id", "user_id", "amount"]},
        ),
        Task(
            name="Clean-Data",
            task_type="data.transform",
            priority=Priority.NORMAL,
            payload={"operations": ["dedup", "normalize", "enrich"], "input_rows": 5000},
        ),
        Task(
            name="Analyze-Patterns",
            task_type="analysis.pattern",
            priority=Priority.HIGH,
            payload={"dataset_size": 4500},
            dependencies=["Clean-Data"],
        ),
        Task(
            name="Decision-Eval",
            task_type="decision.evaluate",
            priority=Priority.NORMAL,
            payload={"rules": [{"field": "risk", "operator": "<", "value": 0.5}], "context": {"risk": 0.3}},
        ),
        Task(
            name="Notify-Complete",
            task_type="exec.notify",
            priority=Priority.LOW,
            payload={"channels": ["email", "slack"], "message": "Pipeline done!"},
        ),
        Task(
            name="Save-Report",
            task_type="exec.file_write",
            priority=Priority.LOW,
            payload={"path": "reports/output.json", "size_estimate": 2048},
        ),
    ]

    # 注册工作流（定义节点之间的 DAG 依赖）
    workflow = Workflow(
        name="DataPipeline",
        description="数据采集 → 清洗 → 分析 → 决策 → 执行 流水线",
        global_config={"project": "demo", "version": "1.0"},
    )
    workflow.add_node(WorkflowNode("fetch_users", "data.fetch", "data", config={"source": "user_db"}))
    workflow.add_node(WorkflowNode("fetch_orders", "data.fetch", "data", config={"source": "order_db"}))
    workflow.add_node(WorkflowNode("clean", "data.transform", "data", depends_on=["fetch_users", "fetch_orders"]))
    workflow.add_node(WorkflowNode("analyze", "analysis.pattern", "analysis", depends_on=["clean"]))
    workflow.add_node(WorkflowNode("decide", "decision.evaluate", "decision", depends_on=["analyze"]))
    workflow.add_node(WorkflowNode("notify", "exec.notify", "executor", depends_on=["decide"]))
    workflow.add_node(WorkflowNode("save", "exec.file_write", "executor", depends_on=["decide"]))

    orchestrator.register_workflow(workflow)

    # 提交独立任务 + 工作流
    for t in tasks:
        await orchestrator.submit_task(t)

    run_id = await orchestrator.submit_workflow(workflow)
    logger.info(f"Workflow submitted: {run_id[:20]}...")

    # 启动编排引擎（后台运行一段时间后停止）
    dispatch_task = asyncio.create_task(orchestrator.start())

    # 等待所有任务处理完毕（最多等 30 秒）
    await asyncio.sleep(2)
    for _ in range(30):
        pending = await orchestrator.get_pending_count()
        if pending == 0:
            break
        await asyncio.sleep(1)

    await orchestrator.stop()
    dispatch_task.cancel()

    # 输出统计
    stats = orchestrator.get_stats()
    stats["pending_tasks"] = await orchestrator.get_pending_count()
    logger.info("\n" + json.dumps(stats, indent=2, ensure_ascii=False, default=str))
    print("\n===== Orchestration Complete =====")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="agent-orch",
        description="多智能体任务编排平台 CLI",
    )
    sub = parser.add_subparsers(dest="command")

    # run 命令
    run_parser = sub.add_parser("run", help="运行示例或指定工作流")
    run_parser.add_argument("--log-level", default="INFO", help="日志级别")
    run_parser.add_argument("--log-file", default=None, help="日志文件路径")
    run_parser.add_argument("--state-dir", default=".orchestration_state", help="状态持久化目录")

    # serve 命令
    serve_parser = sub.add_parser("serve", help="启动 API 服务")
    serve_parser.add_argument("--host", default="0.0.0.0", help="监听地址")
    serve_parser.add_argument("--port", type=int, default=8080, help="监听端口")
    serve_parser.add_argument("--log-level", default="INFO")

    args = parser.parse_args()

    if args.command == "run":
        asyncio.run(_run_example(args))
    elif args.command == "serve":
        from .api.routes import create_app
        from aiohttp import web

        async def _serve() -> None:
            setup_logging(level=args.log_level)
            orch = Orchestrator()
            # 注册默认 Agent 池
            orch.register_agents(
                DataAgent("data-1"),
                DataAgent("data-2"),
                AnalysisAgent("analysis-1"),
                DecisionAgent("decision-1"),
                ExecutorAgent("executor-1"),
            )
            # 后台启动编排引擎
            asyncio.create_task(orch.start())
            app = create_app(orch)
            runner = web.AppRunner(app)
            await runner.setup()
            site = web.TCPSite(runner, args.host, args.port)
            await site.start()
            print(f"API server running at http://{args.host}:{args.port}")

        try:
            asyncio.run(_serve())
        except KeyboardInterrupt:
            print("\nShutting down...")
    else:
        parser.print_help()
        sys.exit(1)


if __name__ == "__main__":
    main()
