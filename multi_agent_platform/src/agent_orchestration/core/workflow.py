"""工作流模型 — DAG 定义任务编排拓扑."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Awaitable


@dataclass
class WorkflowNode:
    """工作流中的节点 — 代表一个任务模板."""

    name: str
    task_type: str
    agent_type: str  # 期望的 Agent 类型
    depends_on: list[str] = field(default_factory=list)
    config: dict[str, Any] = field(default_factory=dict)

    # 条件分支
    condition: Callable[[dict[str, Any]], bool] | None = None


@dataclass
class Workflow:
    """有向无环图定义的工作流."""

    name: str
    description: str = ""
    version: str = "1.0"

    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    nodes: dict[str, WorkflowNode] = field(default_factory=dict)
    global_config: dict[str, Any] = field(default_factory=dict)
    on_success: Callable[[dict[str, Any]], Awaitable[None]] | None = None
    on_failure: Callable[[str, dict[str, Any]], Awaitable[None]] | None = None

    def add_node(self, node: WorkflowNode) -> "Workflow":
        self.nodes[node.name] = node
        return self

    def get_entry_nodes(self) -> list[WorkflowNode]:
        """获取入度为 0 的节点（起始节点）."""
        return [n for n in self.nodes.values() if not n.depends_on]

    def get_next_nodes(self, node_name: str) -> list[WorkflowNode]:
        """获取当前节点的直接后继节点."""
        return [n for n in self.nodes.values() if node_name in n.depends_on]

    def get_depends(self, node_name: str) -> list[WorkflowNode]:
        """获取当前节点依赖的前驱节点."""
        node = self.nodes.get(node_name)
        if not node:
            return []
        return [self.nodes[d] for d in node.depends_on if d in self.nodes]

    def validate(self) -> list[str]:
        """验证工作流合法性（无环、依赖存在等），返回错误列表."""
        errors: list[str] = []
        for name, node in self.nodes.items():
            for dep in node.depends_on:
                if dep not in self.nodes:
                    errors.append(f"节点 '{name}' 依赖不存在的节点 '{dep}'")
        # 检查环
        if not errors:
            try:
                self._topological_sort()
            except ValueError as e:
                errors.append(str(e))
        return errors

    def _topological_sort(self) -> list[str]:
        """拓扑排序，检测环."""
        in_degree: dict[str, int] = {n: 0 for n in self.nodes}
        for node in self.nodes.values():
            for dep in node.depends_on:
                if dep in in_degree:
                    in_degree[node.name] += 1
        queue = [n for n, d in in_degree.items() if d == 0]
        sorted_nodes: list[str] = []
        while queue:
            current = queue.pop(0)
            sorted_nodes.append(current)
            for next_node in self.get_next_nodes(current):
                in_degree[next_node.name] -= 1
                if in_degree[next_node.name] == 0:
                    queue.append(next_node.name)
        if len(sorted_nodes) != len(self.nodes):
            raise ValueError("工作流存在循环依赖")
        return sorted_nodes
