"""消息总线 — Agent 间的异步通信中枢."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any, Callable, Awaitable

from .message import Message
from ..utils.logging import get_logger

MessageHandler = Callable[[Message], Awaitable[None]]
SubscriptionKey = tuple[str, str]  # (agent_id, topic)


class MessageBus:
    """异步消息总线，支持发布-订阅和点对点通信."""

    def __init__(self) -> None:
        self._subscriptions: dict[SubscriptionKey, list[MessageHandler]] = (
            defaultdict(list)
        )
        self._agent_handlers: dict[str, list[MessageHandler]] = defaultdict(list)
        self._broadcast_handlers: list[MessageHandler] = []
        self._message_log: list[Message] = []
        self._lock = asyncio.Lock()
        self._logger = get_logger("MessageBus")

    def subscribe(
        self,
        handler: MessageHandler,
        agent_id: str = "*",
        topic: str = "*",
    ) -> None:
        """订阅消息."""
        self._subscriptions[(agent_id, topic)].append(handler)

    def subscribe_agent(self, agent_id: str, handler: MessageHandler) -> None:
        self._agent_handlers[agent_id].append(handler)

    def subscribe_broadcast(self, handler: MessageHandler) -> None:
        self._broadcast_handlers.append(handler)

    def unsubscribe(
        self,
        handler: MessageHandler,
        agent_id: str = "*",
        topic: str = "*",
    ) -> None:
        """取消订阅."""
        key = (agent_id, topic)
        if handler in self._subscriptions[key]:
            self._subscriptions[key].remove(handler)

    async def publish(self, message: Message) -> None:
        """发布消息到总线."""
        async with self._lock:
            self._message_log.append(message)

        tasks: list[asyncio.Task[None]] = []

        # 通用订阅匹配
        for (agent_id, topic), handlers in self._subscriptions.items():
            if (agent_id == "*" or agent_id == message.recipient) and (
                topic == "*" or topic == message.topic
            ):
                for h in handlers:
                    tasks.append(asyncio.create_task(h(message)))

        # 点对点 — 发给指定 Agent
        if message.recipient != "broadcast" and message.recipient in self._agent_handlers:
            for h in self._agent_handlers[message.recipient]:
                tasks.append(asyncio.create_task(h(message)))

        # 广播
        if message.recipient == "broadcast":
            for h in self._broadcast_handlers:
                tasks.append(asyncio.create_task(h(message)))

        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def send_direct(
        self, sender: str, recipient: str, payload: dict[str, Any], topic: str = "direct"
    ) -> None:
        """发送点对点消息."""
        from .enums import MessageType

        msg = Message(
            msg_type=MessageType.DIRECT,
            sender=sender,
            recipient=recipient,
            topic=topic,
            payload=payload,
        )
        await self.publish(msg)

    async def broadcast(
        self, sender: str, payload: dict[str, Any], topic: str = "broadcast"
    ) -> None:
        """广播消息给所有 Agent."""
        from .enums import MessageType

        msg = Message(
            msg_type=MessageType.BROADCAST,
            sender=sender,
            recipient="broadcast",
            topic=topic,
            payload=payload,
        )
        await self.publish(msg)

    def get_recent_messages(self, limit: int = 100) -> list[Message]:
        return self._message_log[-limit:]
