"""任务调度器 — 基于优先级的任务队列调度."""

from __future__ import annotations

import asyncio
import heapq
from dataclasses import dataclass, field
from typing import Any

from ..core.task import Task
from ..core.enums import Priority, TaskStatus
from ..utils.logging import get_logger


@dataclass(order=True)
class _PrioritizedTask:
    """内部优先级队列条目."""

    priority: int  # 小的先出（取负 Priority 值）
    seq: int
    task: Task = field(compare=False)


class Scheduler:
    """基于优先级的任务调度器."""

    def __init__(self) -> None:
        self._queue: list[_PrioritizedTask] = []
        self._lock = asyncio.Lock()
        self._seq = 0
        self._completed: dict[str, Task] = {}
        self._logger = get_logger("Scheduler")

    async def enqueue(self, task: Task) -> None:
        """将任务加入调度队列."""
        async with self._lock:
            task.status = TaskStatus.QUEUED
            # 优先级高的先出（取负 Priority 值）
            priority = -task.priority.value
            heapq.heappush(self._queue, _PrioritizedTask(priority, self._seq, task))
            self._seq += 1
            self._logger.info(f"Task enqueued: {task.name} (id={task.id[:8]})")

    async def dequeue(self) -> Task | None:
        """从队列取出最高优先级任务."""
        async with self._lock:
            if not self._queue:
                return None
            return heapq.heappop(self._queue).task

    async def peek(self) -> Task | None:
        async with self._lock:
            if not self._queue:
                return None
            return self._queue[0].task

    async def remove(self, task_id: str) -> bool:
        """从队列移除指定任务."""
        async with self._lock:
            for i, item in enumerate(self._queue):
                if item.task.id == task_id:
                    self._queue.pop(i)
                    heapq.heapify(self._queue)
                    return True
            return False

    async def mark_completed(self, task: Task) -> None:
        """标记任务完成并归档."""
        self._completed[task.id] = task

    async def get_pending_count(self) -> int:
        async with self._lock:
            return len(self._queue)

    async def get_queue_snapshot(self) -> list[dict[str, Any]]:
        """获取队列快照（用于监控）."""
        async with self._lock:
            return [
                {
                    "task_id": item.task.id,
                    "name": item.task.name,
                    "priority": item.task.priority.name,
                }
                for item in sorted(self._queue)
            ]
