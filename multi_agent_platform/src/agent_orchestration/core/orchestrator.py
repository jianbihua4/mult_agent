"""编排器 — 多 Agent 任务编排引擎核心."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from .agent import BaseAgent
from .enums import TaskStatus, AgentStatus, Priority
from .message_bus import MessageBus
from .task import Task, TaskResult
from .workflow import Workflow, WorkflowNode
from ..scheduling.scheduler import Scheduler
from ..state.store import StateStore
from ..utils.logging import get_logger


class Orchestrator:
    """多智能体任务编排引擎."""

    def __init__(
        self,
        state_store: StateStore | None = None,
        poll_interval: float = 0.1,
        max_workers: int = 32,
    ) -> None:
        self.message_bus = MessageBus()
        self.scheduler = Scheduler()
        self.state_store = state_store or StateStore()
        self.poll_interval = poll_interval
        self.max_workers = max_workers

        self._agents: dict[str, BaseAgent] = {}
        self._agent_pool: dict[str, list[BaseAgent]] = {}
        self._workflows: dict[str, Workflow] = {}
        self._active_workflows: dict[str, dict[str, Any]] = {}
        self._running = False
        self._task_enqueued = asyncio.Event()
        self._dispatch_tasks: set[asyncio.Task[None]] = set()
        self._logger = get_logger("Orchestrator")
        self._stats: dict[str, Any] = {
            "total_tasks_completed": 0,
            "total_tasks_failed": 0,
            "uptime_start": 0.0,
        }

    def register_agent(self, agent: BaseAgent) -> None:
        """注册一个 Agent 到编排器."""
        agent.register(self.message_bus, self)
        self._agents[agent.id] = agent
        self._agent_pool.setdefault(agent.agent_type, []).append(agent)
        self._logger.info(f"Agent registered: {agent.name} ({agent.agent_type})")

    def register_agents(self, *agents: BaseAgent) -> None:
        for a in agents:
            self.register_agent(a)

    def register_workflow(self, workflow: Workflow) -> list[str]:
        """注册工作流，校验并返回错误列表."""
        self._workflows[workflow.id] = workflow
        errors = workflow.validate()
        if errors:
            self._logger.warning(f"Workflow '{workflow.name}' validation: {errors}")
        else:
            self._logger.info(f"Workflow registered: {workflow.name}")
        return errors

    async def submit_workflow(self, workflow: Workflow) -> str:
        """提交工作流实例：将 DAG 中的节点转为 Task 并排入调度."""
        errors = workflow.validate()
        if errors:
            raise ValueError(f"Workflow validation failed: {errors}")

        run_id = f"{workflow.id}_{int(time.time())}"
        task_map: dict[str, str] = {}  # node_name -> task_id

        # 为每个节点创建 Task
        for node_name, node in workflow.nodes.items():
            p = node.config.get("priority", 1)
            if isinstance(p, int):
                p = Priority(p)
            task = Task(
                name=f"{workflow.name}.{node_name}",
                description=f"Workflow node: {node_name}",
                task_type=node.task_type,
                priority=p,
                timeout=node.config.get("timeout", 300),
                payload={**workflow.global_config, **node.config},
            )
            # 等依赖节点的 task_id 生成后，再注入 dependencies
            task_map[node_name] = task.id

        # 注入依赖关系
        for node_name, node in workflow.nodes.items():
            task_id = task_map[node_name]
            for dep in node.depends_on:
                if dep in task_map:
                    # 查找已有 task（需从 scheduler 或 active workflow 中找）
                    pass

        # 记录活跃工作流
        self._active_workflows[run_id] = {
            "workflow_id": workflow.id,
            "workflow_name": workflow.name,
            "node_task_map": task_map,
            "node_status": {n: TaskStatus.PENDING.value for n in workflow.nodes},
            "started_at": time.time(),
        }

        # 将入口节点任务排入调度
        entry_nodes = workflow.get_entry_nodes()
        for node in entry_nodes:
            task_id = task_map[node.name]
            p = node.config.get("priority", 1)
            if isinstance(p, int):
                p = Priority(p)
            task = Task(
                id=task_id,
                name=f"{workflow.name}.{node.name}",
                task_type=node.task_type,
                priority=p,
                timeout=node.config.get("timeout", 300),
                payload={**workflow.global_config, **node.config},
            )
            await self.scheduler.enqueue(task)
            self._task_enqueued.set()

        self._logger.info(f"Workflow submitted: {workflow.name} (run_id={run_id[:20]}...)")
        return run_id

    async def submit_task(self, task: Task) -> None:
        """直接提交单个任务（非工作流方式）."""
        await self.scheduler.enqueue(task)
        self._task_enqueued.set()

    async def start(self) -> None:
        """启动编排引擎."""
        self._running = True
        self._stats["uptime_start"] = time.time()
        self._logger.info("Orchestrator started")
        await self._dispatch_loop()

    async def stop(self) -> None:
        """优雅停止编排引擎."""
        self._running = False
        self._logger.info("Orchestrator draining...")
        while await self.scheduler.get_pending_count() > 0 or self._dispatch_tasks:
            await asyncio.sleep(0.05)
        await self._shutdown_all_agents()
        self._logger.info("Orchestrator stopped")

    async def _dispatch_loop(self) -> None:
        """主调度循环：从队列取任务 → 选 Agent → 执行."""
        semaphore = asyncio.Semaphore(self.max_workers)

        async def _dispatch_one(task: Task) -> None:
            async with semaphore:
                await self._dispatch_task(task)

        while self._running or await self.scheduler.get_pending_count() > 0 or self._dispatch_tasks:
            task = await self.scheduler.dequeue()
            if task is None:
                self._task_enqueued.clear()
                try:
                    await asyncio.wait_for(
                        self._task_enqueued.wait(), timeout=self.poll_interval
                    )
                except asyncio.TimeoutError:
                    if not self._running and not self._dispatch_tasks:
                        break
                continue

            t = asyncio.create_task(_dispatch_one(task))
            self._dispatch_tasks.add(t)
            t.add_done_callback(self._dispatch_tasks.discard)

    async def _dispatch_task(self, task: Task) -> None:
        """为单个任务分配 Agent 并执行."""
        agent = self._select_agent(task)
        if agent is None:
            # 没有可用 Agent，重新入队
            task.status = TaskStatus.PENDING
            self._logger.warning(f"No agent available for task: {task.name}, requeueing")
            await self.scheduler.enqueue(task)
            self._task_enqueued.set()
            await asyncio.sleep(1)
            return

        assigned = await agent.assign_task(task)
        if not assigned:
            await self.scheduler.enqueue(task)
            self._task_enqueued.set()
            return

        task.status = TaskStatus.RUNNING
        self._logger.info(f"Dispatching: {task.name} → {agent.name}")

        result = await agent.run_task(task)
        await self.scheduler.mark_completed(task)

        if self.state_store:
            await self.state_store.save_task(task)

        if result.success:
            self._stats["total_tasks_completed"] += 1
        else:
            self._stats["total_tasks_failed"] += 1
            # 处理重试
            if task.can_retry():
                task.mark_retrying()
                await self.scheduler.enqueue(task)
                self._task_enqueued.set()
                self._logger.info(f"Retrying task: {task.name} (attempt {task.retry_count})")
            else:
                self._logger.error(f"Task failed permanently: {task.name} — {task.error_message}")

        # 检查工作流后续节点
        await self._process_workflow_dependencies(task)

    def _select_agent(self, task: Task) -> BaseAgent | None:
        """根据任务类型选择最合适的 Agent（考虑负载均衡）."""
        candidates: list[BaseAgent] = []

        # 1. 精确匹配 task_type 的 Agent
        for agent in self._agents.values():
            if agent.can_handle(task):
                candidates.append(agent)

        if not candidates:
            # 2. 广义匹配：从 agent_pool 按类型找
            for agent_type, agents in self._agent_pool.items():
                for agent in agents:
                    if agent.can_handle(task):
                        candidates.append(agent)

        if not candidates:
            return None

        # 负载均衡：选当前负载最小的
        candidates.sort(key=lambda a: len(a._current_tasks))
        return candidates[0]

    async def _process_workflow_dependencies(self, completed_task: Task) -> None:
        """检查完成的任务是否解锁工作流后续节点."""
        for run_id, wf_state in list(self._active_workflows.items()):
            task_map: dict[str, str] = wf_state.get("node_task_map", {})
            # 找到该 task 对应的节点名
            node_name = None
            for n, tid in task_map.items():
                if tid == completed_task.id:
                    node_name = n
                    break
            if node_name is None:
                continue

            workflow = self._workflows.get(wf_state["workflow_id"])
            if workflow is None:
                continue

            wf_state["node_status"][node_name] = completed_task.status.value

            if not completed_task.status == TaskStatus.COMPLETED:
                continue

            # 解锁后继节点
            next_nodes = workflow.get_next_nodes(node_name)
            for next_node in next_nodes:
                tid = task_map[next_node.name]
                # 检查该后继节点的所有前驱是否都已完成
                all_deps_completed = True
                for dep_node in workflow.get_depends(next_node.name):
                    if wf_state["node_status"].get(dep_node.name) != TaskStatus.COMPLETED.value:
                        all_deps_completed = False
                        break
                if all_deps_completed:
                    task_result = completed_task.payload.get("_result", {})
                    merged_payload = {**workflow.global_config, **next_node.config, **task_result}
                    dp = next_node.config.get("priority", 1)
                    if isinstance(dp, int):
                        dp = Priority(dp)
                    new_task = Task(
                        id=tid,
                        name=f"{workflow.name}.{next_node.name}",
                        task_type=next_node.task_type,
                        priority=dp,
                        timeout=next_node.config.get("timeout", 300),
                        payload=merged_payload,
                    )
                    await self.scheduler.enqueue(new_task)
                    self._task_enqueued.set()
                    wf_state["node_status"][next_node.name] = TaskStatus.QUEUED.value

            # 检查工作流是否全部完成
            all_done = all(
                s in (TaskStatus.COMPLETED.value, TaskStatus.FAILED.value)
                for s in wf_state["node_status"].values()
            )
            if all_done:
                self._logger.info(f"Workflow completed: {workflow.name} (run_id={run_id[:20]}...)")
                if self.state_store:
                    await self.state_store.save_workflow_state(run_id, wf_state)

    async def _shutdown_all_agents(self) -> None:
        """关闭所有 Agent."""
        for agent in self._agents.values():
            await agent.shutdown()

    def get_stats(self) -> dict[str, Any]:
        """获取编排器运行统计."""
        uptime = time.time() - self._stats["uptime_start"] if self._running else 0
        return {
            **self._stats,
            "uptime_seconds": round(uptime, 1),
            "registered_agents": len(self._agents),
            "registered_workflows": len(self._workflows),
            "active_workflows": len(self._active_workflows),
            "pending_tasks": None,  # 需异步获取
            "agent_stats": [
                a.get_stats() for a in self._agents.values()
            ],
        }

    async def get_pending_count(self) -> int:
        return await self.scheduler.get_pending_count()
