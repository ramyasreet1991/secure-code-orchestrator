"""
PRISM — FastAPI Demo Server
REST endpoints + Server-Sent Events for the live dashboard.
Run: uvicorn api_server:app --reload --port 8000
"""

import asyncio
import json
import os
import sys
import logging
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, HTMLResponse
from pydantic import BaseModel, Field

logger = logging.getLogger("prism")

sys.path.insert(0, str(Path(__file__).parent))

from orchestrator import PRISMOrchestrator
from mcp_servers import mcp

# DEVGUARD imports
from devguard.orchestrator import devguard_orchestrator
from devguard.policy_store import policy_store
from devguard.agents import SAMPLE_TASKS

# KUBEGUARD imports
from kubeguard.orchestrator import kubeguard_orchestrator
from kubeguard.mock_cluster import MOCK_NAMESPACES, MOCK_PODS


# ── Load synthesized data ──────────────────────────────────────────────────────
from mcp_servers import _load_borrowers
ALL_BORROWERS: List[Dict] = _load_borrowers()

orchestrator = PRISMOrchestrator(ALL_BORROWERS)

# ── FastAPI app ────────────────────────────────────────────────────────────────
app = FastAPI(
    title="PRISM — Proactive Risk Intelligence & Signal Monitor",
    description="JPMC Hackathon 2026 · Multi-agent credit risk platform",
    version="1.0.0",
)
_ALLOWED_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8000").split(",")]
app.add_middleware(CORSMiddleware, allow_origins=_ALLOWED_ORIGINS, allow_methods=["GET", "POST", "OPTIONS"], allow_headers=["Content-Type", "Authorization"])


# ── Request/Response models ────────────────────────────────────────────────────

class InjectStressRequest(BaseModel):
    borrower_id: str
    new_dscr: float = Field(..., ge=0, le=10)

class ScanRequest(BaseModel):
    severity_min: int = Field(4, ge=1, le=5)
    max_decisions: int = Field(3, ge=1, le=50)

class DevguardGenerateRequest(BaseModel):
    task_id: str
    epoch: int = Field(1, ge=1, le=1000)

class DevguardTrainRequest(BaseModel):
    epochs: int = Field(30, ge=1, le=1000)

class KubeDiagnoseRequest(BaseModel):
    namespace: str

class KubeRemediateRequest(BaseModel):
    namespace: str
    action_id: str


class HealthResponse(BaseModel):
    status: str
    borrowers_loaded: int
    decisions_made: int
    version: str

class ReadinessResponse(BaseModel):
    ready: bool
    checks: Dict[str, bool]



# ── UI/Root endpoint ───────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def read_index():
    index_path = Path(__file__).parent / "index.html"
    return HTMLResponse(content=index_path.read_text(), status_code=200)


# ── Portfolio endpoints ────────────────────────────────────────────────────────

@app.get("/api/portfolio/summary")
async def portfolio_summary():
    total_mm  = sum(b["loan_size_mm"] for b in ALL_BORROWERS)
    breaches  = sum(1 for b in ALL_BORROWERS if b["covenant_status"]["is_dscr_breach"])
    warnings  = sum(1 for b in ALL_BORROWERS if b["covenant_status"]["is_dscr_warning"])
    stressed  = sum(1 for b in ALL_BORROWERS if b["stress_arc"] in ["accelerated_stress", "early_deterioration"])

    from collections import defaultdict
    sector_data = defaultdict(lambda: {"count": 0, "exposure": 0, "avg_dscr": []})
    for b in ALL_BORROWERS:
        s = b["sector_code"]
        sector_data[s]["count"] += 1
        sector_data[s]["exposure"] += b["loan_size_mm"]
        sector_data[s]["avg_dscr"].append(b["current_dscr"])

    sectors = {k: {"count": v["count"], "exposure_mm": round(v["exposure"], 1),
                   "avg_dscr": round(sum(v["avg_dscr"]) / len(v["avg_dscr"]), 3),
                   "pct_of_portfolio": round(v["exposure"] / total_mm * 100, 2)}
               for k, v in sector_data.items()}

    return {
        "total_borrowers": len(ALL_BORROWERS),
        "total_exposure_mm": round(total_mm, 1),
        "dscr_breaches": breaches,
        "dscr_warnings": warnings,
        "stressed_arcs": stressed,
        "sectors": sectors,
    }

@app.get("/api/portfolio/alerts")
async def portfolio_alerts(severity_min: int = 3, limit: int = 20):
    r = mcp.call("portfolio", "scan_portfolio_stress", severity_threshold=severity_min)
    return {"alerts": r.data.get("alerts", [])[:limit], "total_scanned": r.data.get("total_scanned", 0)}

@app.get("/api/borrower/{borrower_id}")
async def get_borrower(borrower_id: str):
    r = mcp.call("portfolio", "get_borrower_profile", borrower_id=borrower_id)
    if not r.success:
        raise HTTPException(404, f"Borrower {borrower_id} not found")
    r2 = mcp.call("portfolio", "get_dscr_history", borrower_id=borrower_id, n_quarters=12)
    return {**r.data, "dscr_history": r2.data.get("history", []) if r2.success else []}

@app.get("/api/sector/{sector_code}/news")
async def sector_news(sector_code: str):
    r = mcp.call("notification", "get_sector_news", sector_code=sector_code, n=8)
    return r.data


# ── Agent workflow endpoints ───────────────────────────────────────────────────

@app.post("/api/workflow/inject-stress")
async def inject_stress(req: InjectStressRequest):
    """DEMO ENDPOINT: Inject a DSCR deterioration and trigger full agent workflow."""
    try:
        decision = await orchestrator.inject_and_process(req.borrower_id, req.new_dscr)
        return _decision_to_response(decision)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"Orchestrator error: {str(e)}")

@app.post("/api/workflow/scan")
async def run_scan(req: ScanRequest):
    """Scan full portfolio for stress signals and process top N."""
    decisions = await orchestrator.run_portfolio_scan(
        severity_min=req.severity_min,
        max_decisions=req.max_decisions,
    )
    return {"decisions_processed": len(decisions),
            "decisions": [_decision_to_response(d) for d in decisions]}

@app.get("/api/workflow/decisions")
async def list_decisions():
    return {"decisions": [_decision_to_response(d) for d in orchestrator.decisions]}

@app.get("/api/workflow/decisions/{decision_id}/audit")
async def get_audit_trail(decision_id: str):
    decision = next((d for d in orchestrator.decisions if d.decision_id == decision_id), None)
    if not decision:
        raise HTTPException(404, "Decision not found")
    return {"decision_id": decision_id, "tool_calls": decision.audit_trail,
            "total_calls": decision.total_tool_calls, "latency_ms": decision.total_latency_ms}


# ── MCP tool call passthrough ─────────────────────────────────────────────────

@app.get("/api/mcp/{server}/{tool}")
async def call_mcp_tool(server: str, tool: str, borrower_id: Optional[str] = None,
                         sector_code: Optional[str] = None, shock_bps: int = 200):
    kwargs = {}
    if borrower_id: kwargs["borrower_id"] = borrower_id
    if sector_code: kwargs["sector_code"] = sector_code
    if tool == "scenario_rate_shock": kwargs["shock_bps"] = shock_bps
    r = mcp.call(server, tool, **kwargs)
    return {"tool": f"{server}.{tool}", "success": r.success, "data": r.data}


# ── SSE live event stream ─────────────────────────────────────────────────────

@app.get("/api/events")
async def event_stream():
    """Server-Sent Events for live dashboard updates."""
    async def generate() -> AsyncGenerator[str, None]:
        last_idx = 0
        heartbeat_counter = 0
        while True:
            events = orchestrator.live_events
            while last_idx < len(events):
                event = events[last_idx]
                yield f"data: {json.dumps(event)}\n\n"
                last_idx += 1
                heartbeat_counter = 0
            heartbeat_counter += 1
            if heartbeat_counter >= 50:
                yield ": heartbeat\n\n"
                heartbeat_counter = 0
            await asyncio.sleep(0.3)
    return StreamingResponse(generate(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── Helper ─────────────────────────────────────────────────────────────────────

def _decision_to_response(d) -> Dict:
    resp = {
        "decision_id":    d.decision_id,
        "borrower_id":    d.borrower_id,
        "company_name":   d.company_name,
        "sector_name":    d.sector_name,
        "timestamp":      d.timestamp,
        "risk_verdict":   d.risk_verdict.value,
        "severity":       d.severity.value,
        "consensus_score":d.consensus_score,
        "total_tool_calls": d.total_tool_calls,
        "total_latency_ms": d.total_latency_ms,
    }
    if d.stress_signal:
        resp["stress"] = {"dscr": d.stress_signal.dscr_current, "severity": d.stress_signal.severity.value,
                          "conviction": d.stress_signal.conviction}
    if d.fundamental_verdict:
        resp["fundamental"] = {"credit_score": d.fundamental_verdict.credit_score,
                                "rating": d.fundamental_verdict.credit_quality,
                                "recommendation": d.fundamental_verdict.recommendation,
                                "key_risks": d.fundamental_verdict.key_risks,
                                "conviction": d.fundamental_verdict.conviction}
    if d.contagion_verdict:
        resp["contagion"] = {"affected_count": len(d.contagion_verdict.affected_borrowers),
                              "total_exposure_mm": d.contagion_verdict.total_contagion_mm,
                              "sector_concentration_pct": d.contagion_verdict.sector_concentration_pct,
                              "conviction": d.contagion_verdict.conviction}
    if d.compliance_signal:
        resp["compliance"] = {"verdict": d.compliance_signal.verdict.value,
                               "policy_flags": d.compliance_signal.internal_policy_flags,
                               "remediation_required": d.compliance_signal.remediation_required}
    if d.action_plan:
        resp["action_plan"] = {"risk_score": d.action_plan.risk_score,
                                "risk_verdict": d.action_plan.risk_verdict.value,
                                "action_count": len(d.action_plan.actions),
                                "actions": [{"priority": a.priority.value, "action": a.action,
                                             "owner": a.owner, "deadline": a.deadline} for a in d.action_plan.actions],
                                "executive_summary": d.action_plan.executive_summary,
                                "scenario_200bps_mm": d.action_plan.scenario_200bps_impact_mm}
    return resp


# ── DEVGUARD endpoints ─────────────────────────────────────────────────────────

@app.get("/api/devguard/tasks")
async def devguard_tasks():
    return {
        "tasks": [
            {"id": t.task_id, "title": t.title, "specification": t.specification, "difficulty": t.difficulty}
            for t in SAMPLE_TASKS.values()
        ]
    }

@app.get("/api/devguard/policy")
async def devguard_policy():
    return {
        "weights": {s: policy_store.get_weights(s) for s in policy_store.surfaces},
        "rules": [
            {"id": r["id"], "name": r["name"], "surface": r["surface"], "rule": r["rule"]}
            for r in policy_store.rules
        ]
    }

@app.post("/api/devguard/generate")
async def devguard_generate(req: DevguardGenerateRequest):
    try:
        result = devguard_orchestrator.execute_task(req.task_id, req.epoch)
        return result
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(500, f"DEVGUARD execute error: {str(e)}")

@app.post("/api/devguard/train")
async def devguard_train(req: DevguardTrainRequest):
    try:
        result = devguard_orchestrator.run_training_session(req.epochs)
        return result
    except Exception as e:
        raise HTTPException(500, f"DEVGUARD training error: {str(e)}")


# ── KUBEGUARD endpoints ────────────────────────────────────────────────────────

@app.get("/api/kubeguard/namespaces")
async def kubeguard_namespaces():
    return {
        "namespaces": [
            {
                "name": ns.name,
                "cpu_limit": ns.cpu_limit_cores,
                "cpu_used": ns.cpu_used_cores,
                "mem_limit": ns.mem_limit_gb,
                "mem_used": ns.mem_used_gb,
                "pods_limit": ns.pods_limit,
                "pods_used": ns.pods_used,
                "status": ns.status
            }
            for ns in MOCK_NAMESPACES.values()
        ]
    }

@app.get("/api/kubeguard/namespace/{namespace_name}")
async def get_namespace_details(namespace_name: str):
    if namespace_name not in MOCK_NAMESPACES:
        raise HTTPException(404, f"Namespace {namespace_name} not found")
    ns = MOCK_NAMESPACES[namespace_name]
    pods = MOCK_PODS.get(namespace_name, [])
    return {
        "namespace": {
            "name": ns.name,
            "cpu_limit": ns.cpu_limit_cores,
            "cpu_used": ns.cpu_used_cores,
            "mem_limit": ns.mem_limit_gb,
            "mem_used": ns.mem_used_gb,
            "pods_limit": ns.pods_limit,
            "pods_used": ns.pods_used,
            "status": ns.status
        },
        "pods": [
            {
                "name": p.name,
                "status": p.status.value,
                "cpu_request": p.cpu_request,
                "cpu_limit": p.cpu_limit,
                "mem_request": p.mem_request,
                "mem_limit": p.mem_limit,
                "restarts": p.restarts,
                "events": [
                    {
                        "timestamp": e.timestamp,
                        "event_type": e.event_type,
                        "reason": e.reason,
                        "message": e.message,
                        "component": e.component
                    }
                    for e in p.events
                ]
            }
            for p in pods
        ]
    }

@app.post("/api/kubeguard/diagnose")
async def kubeguard_diagnose(req: KubeDiagnoseRequest):
    try:
        result = await kubeguard_orchestrator.run_diagnostics(req.namespace)
        return result.dict()
    except Exception as e:
        raise HTTPException(500, f"KubeGuard diagnostic error: {str(e)}")

@app.post("/api/kubeguard/remediate")
async def kubeguard_remediate(req: KubeRemediateRequest):
    try:
        result = kubeguard_orchestrator.apply_remediation(req.namespace, req.action_id)
        if not result["success"]:
            raise HTTPException(400, result["message"])
        return result
    except HTTPException as e:
        raise e
    except Exception as e:
        raise HTTPException(500, f"KubeGuard remediation error: {str(e)}")


# ── Health check ───────────────────────────────────────────────────────────────

@app.get("/health", response_model=HealthResponse)
async def health():
    return {"status": "ok", "borrowers_loaded": len(ALL_BORROWERS),
            "decisions_made": len(orchestrator.decisions), "version": "1.0.0"}

@app.get("/health/ready", response_model=ReadinessResponse)
async def readiness():
    checks = {
        "borrowers_loaded": len(ALL_BORROWERS) > 0,
        "mcp_servers": hasattr(mcp, "portfolio") and mcp.portfolio is not None,
        "policy_store": len(policy_store.surfaces) > 0,
    }
    all_ready = all(checks.values())
    if not all_ready:
        from fastapi.responses import JSONResponse
        return JSONResponse(status_code=503, content={"ready": False, "checks": checks})
    return {"ready": True, "checks": checks}

