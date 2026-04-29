"""REST API — 通过 aiohttp 暴露编排器状态与控制."""

from __future__ import annotations

import asyncio
from typing import Any

from aiohttp import web

from ..core.orchestrator import Orchestrator


def create_app(orchestrator: Orchestrator) -> web.Application:
    """创建 aiohttp 应用."""
    app = web.Application()
    app["orchestrator"] = orchestrator
    app.router.add_get("/health", _health)
    app.router.add_get("/stats", _stats)
    app.router.add_get("/agents", _list_agents)
    app.router.add_get("/agents/{agent_id}", _get_agent)
    app.router.add_get("/queue", _queue_status)
    app.router.add_get("/workflows", _list_workflows)
    app.router.add_get("/workflows/{workflow_id}", _get_workflow)
    return app


async def _health(request: web.Request) -> web.Response:
    return web.json_response({"status": "ok"})


async def _stats(request: web.Request) -> web.Response:
    orch: Orchestrator = request.app["orchestrator"]
    stats = orch.get_stats()
    stats["pending_tasks"] = await orch.get_pending_count()
    return web.json_response(stats)


async def _list_agents(request: web.Request) -> web.Response:
    orch: Orchestrator = request.app["orchestrator"]
    agents = [
        a.get_stats() for a in orch._agents.values()
    ]
    return web.json_response(agents)


async def _get_agent(request: web.Request) -> web.Response:
    orch: Orchestrator = request.app["orchestrator"]
    agent_id = request.match_info["agent_id"]
    agent = orch._agents.get(agent_id)
    if not agent:
        return web.json_response({"error": "Agent not found"}, status=404)
    return web.json_response(agent.get_stats())


async def _queue_status(request: web.Request) -> web.Response:
    orch: Orchestrator = request.app["orchestrator"]
    pending = await orch.get_pending_count()
    snapshot = await orch.scheduler.get_queue_snapshot()
    return web.json_response({"pending_count": pending, "queue": snapshot})


async def _list_workflows(request: web.Request) -> web.Response:
    orch: Orchestrator = request.app["orchestrator"]
    workflows = [
        {"id": w.id, "name": w.name, "nodes": len(w.nodes)}
        for w in orch._workflows.values()
    ]
    return web.json_response(workflows)


async def _get_workflow(request: web.Request) -> web.Response:
    orch: Orchestrator = request.app["orchestrator"]
    wf_id = request.match_info["workflow_id"]
    wf = orch._workflows.get(wf_id)
    if not wf:
        return web.json_response({"error": "Workflow not found"}, status=404)
    return web.json_response({
        "id": wf.id,
        "name": wf.name,
        "description": wf.description,
        "nodes": {n: {"type": nd.task_type, "deps": nd.depends_on} for n, nd in wf.nodes.items()},
    })
