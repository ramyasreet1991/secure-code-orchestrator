"""DEVGUARD A2A Endpoint - JSON-RPC 2.0 Agent Communication

Pattern: A2A Protocol for cross-team agent calling
"""

import json
import asyncio
from devguard.orchestrator import devguard_orchestrator


async def get_agent_card() -> dict:
    """Return Agent Card for discovery."""
    return {
        "name": "DEVGUARD",
        "description": "Secure code generation with RL feedback",
        "version": "1.0.0",
        "skills": [{
            "id": "generate_secure_code",
            "name": "Generate secure code",
            "description": "Full secure code workflow"
        }]
    }


async def handle_jsonrpc(data: dict) -> dict:
    """Handle JSON-RPC 2.0 tasks/send requests."""
    method = data.get("method")
    params = data.get("params", {})
    req_id = data.get("id")

    if method == "tasks/send":
        task_id = params.get("id", "task-001")
        message = params.get("message", {})
        task_desc = message.get("parts", [{}])[0].get("text", "")

        try:
            decision = await devguard_orchestrator.process_task(task_desc, task_id)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "id": task_id,
                    "status": {"state": "completed"},
                    "artifacts": [{
                        "parts": [{
                            "type": "text",
                            "text": json.dumps({
                                "verdict": decision.verdict,
                                "security_score": decision.security_score,
                                "latency_ms": decision.total_latency_ms
                            })
                        }]
                    }]
                }
            }
        except Exception as e:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32603, "message": str(e)}}

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Unknown method"}}


class DevguardA2AServer:
    """A2A HTTP server."""

    async def get(self, path: str) -> dict:
        if path == "/.well-known/agent.json":
            return await get_agent_card()
        return {}

    async def post(self, path: str, body: dict) -> dict:
        if path == "/":
            return await handle_jsonrpc(body)
        return {}


server = DevguardA2AServer()
