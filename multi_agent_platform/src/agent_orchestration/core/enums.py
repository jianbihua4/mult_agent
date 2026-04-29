"""枚举定义 — 任务状态、Agent 状态、优先级、消息类型."""

from enum import Enum


class TaskStatus(str, Enum):
    """任务生命周期状态."""

    PENDING = "pending"
    QUEUED = "queued"
    ASSIGNED = "assigned"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"
    RETRYING = "retrying"


class AgentStatus(str, Enum):
    """Agent 生命周期状态."""

    IDLE = "idle"
    BUSY = "busy"
    OFFLINE = "offline"
    ERROR = "error"
    INITIALIZING = "initializing"


class Priority(int, Enum):
    """任务优先级."""

    LOW = 0
    NORMAL = 1
    HIGH = 2
    CRITICAL = 3


class MessageType(str, Enum):
    """消息类型."""

    TASK_REQUEST = "task_request"
    TASK_RESULT = "task_result"
    HEARTBEAT = "heartbeat"
    BROADCAST = "broadcast"
    DIRECT = "direct"
    EVENT = "event"
