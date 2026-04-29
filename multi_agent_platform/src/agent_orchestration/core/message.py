"""消息模型 — Agent 间通信的消息体."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .enums import MessageType


@dataclass
class Message:
    """Agent 间通信的消息."""

    msg_type: MessageType
    sender: str
    recipient: str = "broadcast"
    topic: str = "general"

    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    payload: dict[str, Any] = field(default_factory=dict)
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    correlation_id: str | None = None
    requires_ack: bool = False
    ttl: float = 60.0
