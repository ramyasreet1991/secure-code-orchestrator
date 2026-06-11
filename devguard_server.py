"""
DEVGUARD — Standalone FastAPI Server
Serves the DEVGUARD prompt reinforcement learning loop.
Run: uvicorn devguard_server:app --reload --port 8080
"""

import os
import sys
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).parent))

from devguard.orchestrator import devguard_orchestrator
from devguard.policy_store import policy_store
from devguard.agents import SAMPLE_TASKS

# Initialize FastAPI
app = FastAPI(
    title="DEVGUARD — Autonomous Code Securer",
    description="Standalone Prompt-Policy RL Secure Coding Engine",
    version="1.0.0",
)

# Enable CORS
import os
_ALLOWED_ORIGINS = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://localhost:8080").split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"]
)

# Request Models
class DevguardGenerateRequest(BaseModel):
    task_id: str
    epoch: int = 1

class DevguardTrainRequest(BaseModel):
    epochs: int = 30


# ── UI/Root Route ─────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def read_index():
    index_path = Path(__file__).parent / "devguard_index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend HTML file not found.")
    return HTMLResponse(content=index_path.read_text(), status_code=200)


# ── DEVGUARD Endpoints ────────────────────────────────────────────────────────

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
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DEVGUARD execute error: {str(e)}")

@app.post("/api/devguard/train")
async def devguard_train(req: DevguardTrainRequest):
    try:
        result = devguard_orchestrator.run_training_session(req.epochs)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"DEVGUARD training error: {str(e)}")

@app.post("/api/devguard/reset")
async def devguard_reset():
    try:
        policy_store.reset_policies()
        return {"status": "ok", "message": "Prompt policies successfully reset to uniform distribution."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reset error: {str(e)}")


# ── Health Check ──────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "devguard-standalone",
        "surfaces_tracked": len(policy_store.surfaces),
        "rules_count": len(policy_store.rules),
        "version": "1.0.0"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("devguard_server:app", host="127.0.0.1", port=8080, reload=True)
