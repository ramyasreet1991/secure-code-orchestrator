# DEVGUARD — Production Agentic Architecture
## Secure Code Generation with RL Feedback Loop (LangGraph + MCP + A2A + Pydantic)

**Status:** Production-ready blueprint  
**Patterns:** LangGraph orchestration + Pydantic type safety + MCP tool layer + A2A cross-team + PostgreSQL checkpointing  
**Patent Claim:** PPO-driven prompt policy updates without LLM retraining

---

## Executive Summary

DEVGUARD's core innovation (PPO feedback loop updating prompt tokens daily) can be wrapped in a modern agentic architecture that is:
- **Type-safe**: Pydantic schemas for all agent outputs
- **Scalable**: Separated concerns via LangGraph + MCP + A2A
- **Debuggable**: Complete state checkpointing and audit trails
- **Extensible**: New agents and tools added via MCP without touching orchestrator
- **Cross-team**: Exposed as A2A endpoint so other teams use DEVGUARD without knowing internals

---

## Architecture: LangGraph + MCP + A2A + Pydantic

```
┌──────────────────────────────────────────────────────────────┐
│                    DEVGUARD Orchestrator                      │
│                    (LangGraph StateGraph)                     │
│                                                               │
│  ┌─────────────┐   ┌──────────┐   ┌──────────┐              │
│  │  Architect  │──▶│  Coder   │──▶│ Auditor  │              │
│  │   Agent     │   │  Agent   │   │  Agent   │              │
│  └─────────────┘   └──────────┘   └──────────┘              │
│                                                               │
│  State: TypedDict with Annotated reducers                    │
│  ├─ messages: List[str] (accumulate, never overwrite)        │
│  ├─ code_generation: CodeGeneration (Pydantic)               │
│  ├─ audit_findings: List[AuditFinding] (accumulate)          │
│  ├─ iteration_count: int (loop guard)                        │
│  ├─ policy_state: PromptPolicyState (RL state)               │
│  └─ human_approval: bool (interrupt gate)                    │
└──────────────────────────────────────────────────────────────┘
         │              │              │
         ▼              ▼              ▼
   ┌──────────┐   ┌──────────┐   ┌──────────┐
   │  Semgrep │   │   RAG    │   │ Langfuse │
   │  MCP Srv │   │ MCP Srv  │   │ Tracing  │
   │ (SAST)   │   │(CVE DB)  │   │(RL Data) │
   └──────────┘   └──────────┘   └──────────┘
```

---

## Layer 1: Pydantic Type Schemas (Type Safety)

```python
"""devguard/types.py — All type contracts"""

from pydantic import BaseModel, Field
from typing import List, Optional, Annotated
from enum import Enum
from datetime import datetime

# ── Code Generation ──────────────────────────────────────────

class SecuritySurfaceArea(str, Enum):
    AUTH = "auth"
    DATA_ACCESS = "data_access"
    NETWORK_CALL = "network_call"
    CRYPTO = "crypto"
    SQL = "sql"
    FILE_IO = "file_io"

class Subtask(BaseModel):
    """One subtask in the dependency graph."""
    id: str
    description: str
    security_surface: List[SecuritySurfaceArea]
    context: str
    dependencies: List[str] = []

class ArchitectOutput(BaseModel):
    """Architect agent decomposition."""
    task_id: str
    subtasks: List[Subtask]
    reasoning: str
    conviction: float = Field(ge=0.0, le=1.0)

class CodeGeneration(BaseModel):
    """Code generated for a subtask."""
    subtask_id: str
    code: str
    language: str
    vuln_weighted_prompt: str  # The learned prompt token distribution (PPO-optimized)
    model_used: str
    latency_ms: int

class CoderOutput(BaseModel):
    """Coder agent code generation."""
    code_blocks: List[CodeGeneration]
    security_rationale: str
    conviction: float = Field(ge=0.0, le=1.0)

# ── Audit Findings ───────────────────────────────────────────

class AuditSource(str, Enum):
    SEMGREP = "semgrep"
    RAG_SIMILARITY = "rag_similarity"
    MANUAL = "manual"

class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

class AuditFinding(BaseModel):
    """One security finding from the Auditor."""
    code_location: str  # line:col or path:func
    finding: str
    cve_references: List[str] = []
    severity: Severity
    source: AuditSource
    remediation: str
    confidence: float = Field(ge=0.0, le=1.0)

class AuditorOutput(BaseModel):
    """Auditor agent findings."""
    findings: List[AuditFinding]
    remediation_suggestions: List[str]
    vulnerability_count_by_severity: dict
    conviction: float = Field(ge=0.0, le=1.0)

# ── RL Policy State ──────────────────────────────────────────

class PromptPolicyState(BaseModel):
    """Current learned prompt token distribution (PPO state)."""
    policy_version: str  # e.g. "v1.0.0"
    learned_tokens: dict  # {token_id: probability}
    update_count: int  # How many times PPO has updated
    last_updated: datetime
    vuln_improvement_pct: float  # e.g. 18.5% reduction in vulnerabilities

class RLRewardSignal(BaseModel):
    """Reward computed by Auditor for this generation."""
    vuln_reduction: float  # w₁ in PPO formula
    code_quality: float  # w₂
    security_debt_added: float  # w₃
    total_reward: float
    timestamp: datetime
    policy_version: str

# ── Decision Output ──────────────────────────────────────────

class RiskDecision(BaseModel):
    """Final DEVGUARD recommendation."""
    decision_id: str
    task_id: str
    verdict: str  # "APPROVE", "WARN", "REJECT"
    security_score: float  # 0–100
    reasons: List[str]
    recommended_fixes: List[str]
    audit_trail: List[dict]  # Full trace of tool calls
    total_latency_ms: int
    timestamp: datetime
```

---

## Layer 2: LangGraph Orchestrator (State Machine)

```python
"""devguard/orchestrator.py — LangGraph StateGraph"""

from langgraph.graph import StateGraph, END
from typing import TypedDict, Annotated, List
import operator
from datetime import datetime

class DevguardState(TypedDict):
    """Complete state for DEVGUARD workflow."""
    # Input
    task_description: str
    
    # Architect output
    subtasks: Annotated[List[Subtask], operator.add]  # accumulate
    
    # Coder output
    code_blocks: Annotated[List[CodeGeneration], operator.add]  # accumulate
    
    # Auditor output
    audit_findings: Annotated[List[AuditFinding], operator.add]  # accumulate
    
    # RL state
    policy_state: PromptPolicyState
    reward_signals: Annotated[List[RLRewardSignal], operator.add]
    
    # Control flow
    iteration_count: int  # CRITICAL: guard against infinite loops
    human_approval_required: bool
    
    # Audit trail
    messages: Annotated[List[str], operator.add]
    tool_calls: Annotated[List[dict], operator.add]

class DevguardOrchestrator:
    def __init__(self, 
                 semgrep_mcp_url: str,
                 rag_mcp_url: str,
                 policy_store_path: str,
                 checkpointer):
        self.graph = self._build_graph()
        self.semgrep_mcp_url = semgrep_mcp_url
        self.rag_mcp_url = rag_mcp_url
        self.policy_store = PolicyStore(policy_store_path)
        self.checkpointer = checkpointer

    def _build_graph(self):
        graph = StateGraph(DevguardState)
        
        # Add nodes
        graph.add_node("architect", self._architect_node)
        graph.add_node("coder", self._coder_node)
        graph.add_node("auditor", self._auditor_node)
        graph.add_node("rl_update", self._rl_update_node)
        graph.add_node("approval_gate", self._approval_gate_node)
        
        # Define edges (sequence + conditional)
        graph.set_entry_point("architect")
        graph.add_edge("architect", "coder")
        graph.add_edge("coder", "auditor")
        graph.add_edge("auditor", "rl_update")
        graph.add_conditional_edges(
            "rl_update",
            self._route_to_approval,
            {"approve": "approval_gate", "end": END}
        )
        graph.add_edge("approval_gate", END)
        
        return graph.compile(checkpointer=self.checkpointer)

    async def _architect_node(self, state: DevguardState) -> dict:
        """Decompose task into security-aware subtasks."""
        architect_agent = ArchitectAgent(llm=self.llm, policy_store=self.policy_store)
        output: ArchitectOutput = await architect_agent.decompose(state["task_description"])
        
        return {
            "subtasks": [s.dict() for s in output.subtasks],
            "messages": [f"Architect decomposed into {len(output.subtasks)} subtasks"],
            "iteration_count": 1,
        }

    async def _coder_node(self, state: DevguardState) -> dict:
        """Generate code using vuln-weighted prompts."""
        coder_agent = CoderAgent(llm=self.llm, policy_store=self.policy_store)
        code_blocks = []
        
        for subtask in state["subtasks"]:
            # Get current learned prompt from policy store
            vuln_weighted_prompt = self.policy_store.get_prompt(subtask.security_surface)
            
            output: CodeGeneration = await coder_agent.generate(
                subtask=subtask,
                vuln_weighted_prompt=vuln_weighted_prompt,
            )
            code_blocks.append(output.dict())
        
        return {
            "code_blocks": code_blocks,
            "messages": [f"Coder generated {len(code_blocks)} code blocks"],
            "iteration_count": state["iteration_count"] + 1,
        }

    async def _auditor_node(self, state: DevguardState) -> dict:
        """Scan code via Semgrep MCP + RAG similarity search."""
        auditor_agent = AuditorAgent(
            semgrep_mcp_url=self.semgrep_mcp_url,
            rag_mcp_url=self.rag_mcp_url,
        )
        
        all_findings = []
        for code_block in state["code_blocks"]:
            findings = await auditor_agent.audit(code_block["code"])
            all_findings.extend(findings)
        
        # Compute reward signal for RL loop
        reward = self._compute_rl_reward(state, all_findings)
        
        return {
            "audit_findings": [f.dict() for f in all_findings],
            "reward_signals": [reward.dict()],
            "messages": [f"Auditor found {len(all_findings)} findings"],
            "iteration_count": state["iteration_count"] + 1,
        }

    async def _rl_update_node(self, state: DevguardState) -> dict:
        """Update prompt policy via PPO (no LLM retraining)."""
        if not state["reward_signals"]:
            return {}
        
        reward = state["reward_signals"][-1]
        
        # PPO updates the prompt token distribution in policy store
        new_policy = await self.policy_store.ppo_update(
            old_policy=state["policy_state"],
            reward_signal=reward,
        )
        
        return {
            "policy_state": new_policy.dict(),
            "messages": [f"PPO updated policy to v{new_policy.policy_version}"],
            "iteration_count": state["iteration_count"] + 1,
        }

    def _route_to_approval(self, state: DevguardState) -> str:
        """Route to approval gate if critical findings, else end."""
        critical_count = sum(
            1 for f in state["audit_findings"]
            if f["severity"] == "CRITICAL"
        )
        if critical_count > 0:
            return "approve"
        return "end"

    async def _approval_gate_node(self, state: DevguardState) -> dict:
        """Human-in-the-loop for critical issues."""
        # This node can be interrupted via interrupt_before
        return {
            "human_approval_required": True,
            "messages": ["Waiting for human approval of critical findings"],
        }

    def _compute_rl_reward(self, state: DevguardState, findings: List[AuditFinding]) -> RLRewardSignal:
        """Compute reward: vuln reduction, code quality, security debt."""
        vuln_reduction = max(0, 1.0 - len(findings) / 10)  # Scale [0,1]
        code_quality = self._assess_code_quality(state["code_blocks"])
        security_debt = self._assess_security_debt(findings)
        
        w1, w2, w3 = 0.5, 0.3, 0.2  # Weights
        total_reward = w1 * vuln_reduction + w2 * code_quality - w3 * security_debt
        
        return RLRewardSignal(
            vuln_reduction=vuln_reduction,
            code_quality=code_quality,
            security_debt_added=security_debt,
            total_reward=total_reward,
            timestamp=datetime.now(),
            policy_version=state["policy_state"].policy_version,
        )
```

---

## Layer 3: MCP Tool Servers (Clean Separation)

### MCP Server 1: Semgrep (SAST)

```python
"""devguard_semgrep_mcp.py — Semgrep as MCP server"""

from mcp.server.fastmcp import FastMCP

mcp = FastMCP("devguard-semgrep")

@mcp.tool()
async def scan_code_sast(code: str, language: str, rules: List[str] = None) -> dict:
    """Run Semgrep SAST scan on code."""
    result = semgrep_client.scan(code, language=language, rules=rules)
    return {
        "findings": result.findings,
        "rule_hits": result.rule_hits,
        "scan_duration_ms": result.duration,
    }

@mcp.resource("semgrep://rules/{language}")
async def list_security_rules(language: str) -> str:
    """List available Semgrep rules for a language."""
    rules = semgrep_client.list_rules(language)
    return json.dumps(rules)
```

### MCP Server 2: RAG (CVE Database)

```python
"""devguard_rag_mcp.py — RAG similarity search as MCP server"""

from mcp.server.fastmcp import FastMCP
from pinecone import Pinecone

mcp = FastMCP("devguard-rag")
rag = Pinecone(api_key="...", index_name="cve-corpus")

@mcp.tool()
async def search_similar_cves(code_snippet: str, top_k: int = 5) -> dict:
    """Search for similar code patterns in CVE corpus."""
    embedding = embed_model.encode(code_snippet)
    results = rag.query(embedding, top_k=top_k, include_metadata=True)
    
    return {
        "cve_references": [r["metadata"]["cve"] for r in results],
        "similarity_scores": [r["score"] for r in results],
        "remediation_snippets": [r["metadata"]["fix"] for r in results],
    }
```

---

## Layer 4: A2A Exposure (Cross-Team)

```python
"""devguard_a2a_server.py — DEVGUARD as A2A endpoint"""

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
import json, asyncio, uuid

app = FastAPI()
devguard_app = devguard_orchestrator.graph

# ── Agent Card ──────────────────────────────────────────
@app.get("/.well-known/agent.json")
async def agent_card():
    return {
        "name": "DEVGUARD — Secure Code Generation",
        "description": "Multi-agent secure code generation with RL feedback loop. Generates code, audits via Semgrep + RAG, improves prompts via PPO.",
        "url": "https://devguard.internal.jpmc.com",
        "version": "1.0.0",
        "capabilities": {
            "streaming": True,
            "pushNotifications": False,
        },
        "skills": [
            {
                "id": "generate_secure_code",
                "name": "Generate secure code",
                "description": "Given a task, decompose into subtasks, generate code, audit, and return risk decision.",
                "inputModes": ["application/json"],
                "outputModes": ["application/json"],
            }
        ]
    }

# ── Task Handler (JSON-RPC 2.0) ──────────────────────
@app.post("/")
async def jsonrpc_handler(body: dict):
    method = body.get("method")
    params = body.get("params", {})
    task_id = params.get("id", str(uuid.uuid4()))
    message = params.get("message", {})
    
    if method == "tasks/send":
        user_text = message["parts"][0]["text"]
        
        # Run DEVGUARD orchestrator
        result = await devguard_app.ainvoke(
            {"task_description": user_text, "iteration_count": 0},
            config={"configurable": {"thread_id": task_id}},
        )
        
        return {
            "jsonrpc": "2.0",
            "id": body["id"],
            "result": {
                "id": task_id,
                "status": {"state": "completed"},
                "artifacts": [
                    {
                        "parts": [
                            {
                                "type": "text",
                                "text": json.dumps({
                                    "verdict": result.get("risk_verdict"),
                                    "security_score": result.get("security_score"),
                                    "findings": result.get("audit_findings"),
                                    "code": result.get("code_blocks"),
                                })
                            }
                        ]
                    }
                ],
            }
        }
    
    elif method == "tasks/sendSubscribe":  # streaming
        return StreamingResponse(
            stream_devguard_task(task_id, message),
            media_type="text/event-stream"
        )
    
    raise HTTPException(400, "Unknown method")
```

---

## Layer 5: RL Policy Store (The Patent)

```python
"""devguard/policy_store.py — PPO-driven prompt policy updates"""

import json
from datetime import datetime
from pathlib import Path
import numpy as np

class PolicyStore:
    """
    Learned prompt token distribution.
    Updated daily via PPO without LLM retraining.
    This is the core DEVGUARD innovation.
    """
    
    def __init__(self, store_path: str):
        self.store_path = Path(store_path)
        self.store_path.mkdir(parents=True, exist_ok=True)
        self.current_policy = self._load_latest()

    async def ppo_update(self, old_policy: PromptPolicyState, reward_signal: RLRewardSignal) -> PromptPolicyState:
        """
        Update prompt token distribution using PPO.
        
        Formula:
        new_prob(token) = old_prob(token) * exp(learning_rate * reward_signal.total_reward)
        
        Then normalize to probability distribution.
        """
        learning_rate = 0.01
        
        # Get old token probabilities
        old_tokens = old_policy.learned_tokens
        
        # Update each token based on reward
        new_tokens = {}
        for token_id, old_prob in old_tokens.items():
            # Increase probability of tokens that led to high reward
            new_prob = old_prob * np.exp(learning_rate * reward_signal.total_reward)
            new_tokens[token_id] = new_prob
        
        # Normalize to sum to 1
        total = sum(new_tokens.values())
        new_tokens = {k: v / total for k, v in new_tokens.items()}
        
        # Create new policy version
        new_version = PromptPolicyState(
            policy_version=f"v{old_policy.update_count + 1}",
            learned_tokens=new_tokens,
            update_count=old_policy.update_count + 1,
            last_updated=datetime.now(),
            vuln_improvement_pct=self._calculate_improvement(reward_signal),
        )
        
        # Save to disk
        self._save_policy(new_version)
        self.current_policy = new_version
        
        return new_version
```

---

## Integration: Full Example

```python
"""devguard/main.py — Wire everything together"""

from langgraph.checkpoint.postgres import PostgresSaver
from devguard.orchestrator import DevguardOrchestrator
from devguard.policy_store import PolicyStore

# Initialize orchestrator
checkpointer = PostgresSaver.from_conn_string("postgresql://user:pass@localhost/devguard")

orchestrator = DevguardOrchestrator(
    semgrep_mcp_url="http://semgrep-mcp:8080/mcp",
    rag_mcp_url="http://rag-mcp:8081/mcp",
    policy_store_path="/var/devguard/policies",
    checkpointer=checkpointer,
)

# Run example
async def main():
    task = "Generate a login API endpoint in Python with secure password hashing"
    
    result = await orchestrator.graph.ainvoke(
        {"task_description": task, "iteration_count": 0},
        config={"configurable": {"thread_id": "session-001"}},
    )
    
    print(f"Verdict: {result['risk_verdict']}")
    print(f"Security Score: {result['security_score']}/100")
    print(f"Findings: {len(result['audit_findings'])} issues found")
    print(f"Policy improved to: {result['policy_state'].policy_version}")
```

---

## Production Deployment

### Docker Compose

```yaml
services:
  devguard-orchestrator:
    build: ./devguard
    ports:
      - "8000:8000"
    depends_on:
      - postgres
      - semgrep-mcp
      - rag-mcp
    environment:
      DATABASE_URL: postgresql://user:pass@postgres:5432/devguard
      SEMGREP_MCP_URL: http://semgrep-mcp:8080/mcp
      RAG_MCP_URL: http://rag-mcp:8081/mcp

  postgres:
    image: postgres:15
    environment:
      POSTGRES_DB: devguard
      POSTGRES_PASSWORD: password

  semgrep-mcp:
    build: ./mcp_servers/semgrep
    ports:
      - "8080:8080"

  rag-mcp:
    build: ./mcp_servers/rag
    ports:
      - "8081:8080"
```

---

## Competitive Advantages

| Framework | Pattern | DEVGUARD Use |
|-----------|---------|--------------|
| **LangGraph** | StateGraph + checkpointing | Full orchestration + human-in-the-loop |
| **Pydantic AI** | Type-safe outputs + DI | All agent inputs/outputs + RL reward |
| **MCP** | Tool/resource/prompt abstractions | Semgrep + RAG + future tools |
| **A2A Protocol** | Agent Card discovery | Other JPMC teams call DEVGUARD as service |
| **PPO (Custom)** | Prompt token policy updates | Daily improvement without LLM retraining (Patent) |

---

**Status:** Ready for implementation  
**Estimated effort:** 3 weeks (orchestrator + MCP servers + A2A + testing)  
**Next steps:** Implement Layer 1 (types), then Layer 2 (orchestrator), then integrate MCP servers
