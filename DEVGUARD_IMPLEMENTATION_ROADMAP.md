# DEVGUARD Implementation Roadmap
## From Architecture Blueprint to Production Code (3 Weeks)

**Goal:** Transform DEVGUARD from single-orchestrator to multi-agent system with state management, type safety, tool discovery, and cross-team exposure.

**Starting Point:** Existing `devguard_server.py`, `api_server.py` with endpoints at `/api/devguard/*`

**Deliverable:** Production-ready agentic system following LangGraph + MCP + A2A patterns from the HTML reference.

---

## Week 1: Type Safety & State Machine (Foundation)

### Phase 1A: Create Pydantic Type Layer
**File:** `devguard/types.py`  
**Duration:** 4 hours  
**Patterns used:** Pydantic AI pattern from HTML (output schema enforcement)

**Checklist:**
- [ ] Define all Pydantic BaseModel classes from DEVGUARD_AGENTIC_ARCHITECTURE.md Layer 1
  - [ ] `SecuritySurfaceArea` enum
  - [ ] `Subtask`, `ArchitectOutput` models
  - [ ] `CodeGeneration`, `CoderOutput` models
  - [ ] `AuditFinding`, `AuditorOutput` models
  - [ ] `PromptPolicyState`, `RLRewardSignal` models
  - [ ] `RiskDecision` model (final output)
- [ ] Add JSON Schema exports (for OpenAPI auto-documentation)
- [ ] Write 3 unit tests per model (valid + invalid data)
- [ ] Verify all `Field(ge=0.0, le=1.0)` constraints work

---

### Phase 1B: Build LangGraph StateGraph
**File:** `devguard/orchestrator.py`  
**Duration:** 6 hours  
**Patterns used:** LangGraph StateGraph with Annotated reducers (from HTML reference)

**Checklist:**
- [ ] Create `DevguardState` TypedDict with Annotated reducers
  - [ ] `messages: Annotated[List[str], operator.add]` (accumulate messages)
  - [ ] `code_blocks: Annotated[List[CodeGeneration], operator.add]` (append, never overwrite)
  - [ ] `audit_findings: Annotated[List[AuditFinding], operator.add]` (accumulate)
  - [ ] `iteration_count: int` (loop guard — max 5 iterations)
  - [ ] `policy_state: PromptPolicyState` (replaces old policy)
  - [ ] `reward_signals: Annotated[List[RLRewardSignal], operator.add]`
  
- [ ] Create StateGraph with 5 nodes:
  - [ ] `_architect_node(state)` → returns {"subtasks": ..., "messages": ...}
  - [ ] `_coder_node(state)` → returns {"code_blocks": ..., "messages": ...}
  - [ ] `_auditor_node(state)` → returns {"audit_findings": ..., "reward_signals": ...}
  - [ ] `_rl_update_node(state)` → returns {"policy_state": ..., "messages": ...}
  - [ ] `_approval_gate_node(state)` → human-in-the-loop (can be interrupted)

- [ ] Wire edges:
  - [ ] architect → coder → auditor → rl_update
  - [ ] rl_update → conditional: if critical findings → approval_gate, else → END
  
- [ ] Add PostgreSQL checkpointer:
  ```python
  from langgraph.checkpoint.postgres import PostgresSaver
  checkpointer = PostgresSaver.from_conn_string("postgresql://...")
  graph.compile(checkpointer=checkpointer)
  ```

- [ ] Implement iteration guard:
  ```python
  if state["iteration_count"] > 5:
      return {"messages": ["Max iterations reached"], ...}
  ```

- [ ] Test: run `orchestrator.graph.ainvoke()` with synthetic task

---

### Phase 1C: Wire Existing Agents into Nodes
**File:** Update `devguard/agents.py` (if exists) or create it  
**Duration:** 4 hours  

**Checklist:**
- [ ] Create/update `ArchitectAgent` class with `async decompose(task_desc)` method
- [ ] Create/update `CoderAgent` class with `async generate(subtask, vuln_weighted_prompt)` method
- [ ] Create/update `AuditorAgent` class with `async audit(code)` method
  - Initially: stub implementations returning fake data
  - Later: integrate Semgrep + RAG MCP calls
- [ ] Each agent returns proper Pydantic model (ArchitectOutput, CoderOutput, AuditorOutput)
- [ ] Add `conviction` scores (0.0-1.0) to each output

---

## Week 2: MCP Tool Servers & Tool Discovery

### Phase 2A: Create MCP Server for Semgrep (SAST)
**File:** `mcp_servers/devguard_semgrep.py`  
**Duration:** 3 hours  
**Patterns used:** FastMCP @mcp.tool() decorator (from HTML reference)

**Checklist:**
- [ ] Create FastMCP server:
  ```python
  from mcp.server.fastmcp import FastMCP
  mcp = FastMCP("devguard-semgrep")
  ```
  
- [ ] Add 2 tools:
  - [ ] `scan_code_sast(code: str, language: str, rules: List[str])` → returns findings
  - [ ] `list_security_rules(language: str)` → returns available rules
  
- [ ] Add 1 resource:
  - [ ] `semgrep://rules/{language}` → metadata about rules
  
- [ ] Run on Streamable HTTP (not stdio)

- [ ] Test with curl to verify response format

---

### Phase 2B: Create MCP Server for RAG (CVE Database)
**File:** `mcp_servers/devguard_rag.py`  
**Duration:** 3 hours  
**Patterns used:** FastMCP + vector database integration (from HTML reference)

**Checklist:**
- [ ] Create FastMCP server for CVE corpus:
  ```python
  from mcp.server.fastmcp import FastMCP
  from pinecone import Pinecone
  
  mcp = FastMCP("devguard-rag")
  rag = Pinecone(api_key="...", index_name="cve-corpus")
  ```

- [ ] Add 1 tool:
  - [ ] `search_similar_cves(code_snippet: str, top_k: int = 5)` → returns CVE matches + remediation
  
- [ ] Run on Streamable HTTP on separate port

---

### Phase 2C: Integrate MCP Calls into AuditorAgent
**File:** Update `devguard/agents.py`  
**Duration:** 4 hours  

**Checklist:**
- [ ] Update `AuditorAgent.audit(code)` to call both MCP servers
- [ ] Merge findings from Semgrep + RAG into single AuditFinding list
- [ ] Test: Generate code → run through auditor → verify findings from both sources

---

## Week 3: RL Feedback Loop, A2A Exposure, & Production Ready

### Phase 3A: Implement PPO Policy Update (The Patent)
**File:** `devguard/policy_store.py`  
**Duration:** 3 hours  
**Patterns used:** Custom PPO implementation

**Checklist:**
- [ ] Create `PolicyStore` class with state persistence
- [ ] Implement `get_prompt(security_surface)` → returns vuln-weighted prompt
- [ ] Implement `ppo_update(old_policy, reward_signal)` → returns new PromptPolicyState
  - PPO formula: new_prob(token) = old_prob(token) * exp(lr * reward)
  - Normalize to probability distribution
- [ ] Save policies to disk (immutable log): `policy_v0.json`, `policy_v1.json`, etc.
- [ ] Test: inject reward signal → verify token probabilities update

---

### Phase 3B: Compute Reward Signal (RL Trainer Loop)
**File:** Update `devguard/orchestrator.py`  
**Duration:** 2 hours  

**Checklist:**
- [ ] In `_auditor_node`, compute `RLRewardSignal`:
  - Vuln reduction: fewer findings → higher reward
  - Code quality: structural metrics
  - Security debt: findings severity weighted
- [ ] In `_rl_update_node`, call `policy_store.ppo_update()`
- [ ] Track policy improvements over time

---

### Phase 3C: Expose as A2A Endpoint (Cross-Team)
**File:** `devguard_a2a_server.py`  
**Duration:** 4 hours  
**Patterns used:** A2A Protocol + JSON-RPC 2.0 (from HTML reference)

**Checklist:**
- [ ] Create FastAPI app with 3 endpoints:
  - [ ] `GET /.well-known/agent.json` → Agent Card (discoverable)
  - [ ] `POST /` → JSON-RPC handler for `tasks/send` (execute)
  - [ ] `POST /` → JSON-RPC handler for `tasks/sendSubscribe` (streaming)

- [ ] Test from curl that other services can discover and call DEVGUARD

---

### Phase 3D: Docker Compose & Production Deployment
**File:** `docker-compose.yml`  
**Duration:** 2 hours  

**Checklist:**
- [ ] Define 5 services:
  - [ ] devguard-orchestrator (main service)
  - [ ] postgres (PostgreSQL for checkpointing)
  - [ ] semgrep-mcp (SAST tool server)
  - [ ] rag-mcp (RAG/CVE tool server)
  - [ ] langfuse (optional observability)

- [ ] Create Dockerfile for devguard orchestrator
- [ ] Health checks for all services
- [ ] Volume mounts for policy store (persistence)

---

### Phase 3E: Update API Server Integration
**File:** Update `api_server.py`  
**Duration:** 1 hour  

**Checklist:**
- [ ] Import new types from devguard.types
- [ ] Update `/api/devguard/generate` endpoint to use LangGraph orchestrator
- [ ] Update `/api/devguard/policy` endpoint to return current PromptPolicyState
- [ ] Ensure backward compatibility with existing endpoints

---

## Integration Testing Checklist

- [ ] **Unit tests** for each layer (types, orchestrator, agents, policy store)
  - [ ] 20+ tests, >80% code coverage

- [ ] **Integration tests** for full workflow
  - [ ] Task → Architect → Coder → Auditor → RL Update → end-to-end
  - [ ] Verify state accumulates correctly
  - [ ] Verify iteration guard stops infinite loops

- [ ] **MCP integration tests**
  - [ ] Semgrep server responds to scan requests
  - [ ] RAG server returns CVE matches
  - [ ] AuditorAgent merges results from both

- [ ] **A2A protocol tests**
  - [ ] Agent Card is discoverable
  - [ ] JSON-RPC requests work
  - [ ] Streaming returns events

- [ ] **Performance tests**
  - [ ] Full workflow completes in <60 seconds
  - [ ] PostgreSQL checkpointer persists state correctly

---

## Success Criteria (End of Week 3)

✅ **All layers implemented:**
- Pydantic type safety (Layer 1)
- LangGraph orchestrator (Layer 2)
- MCP tool servers (Layer 3)
- A2A cross-team exposure (Layer 4)
- PPO reward loop (Layer 5)

✅ **Production deployment ready:**
- Docker Compose spins up all services
- PostgreSQL persists state
- Health checks pass
- All endpoints documented in OpenAPI

✅ **Competitive advantages visible:**
- Type safety: zero runtime type errors
- State management: full audit trail via LangGraph checkpointing
- Tool discovery: new tools added via MCP without touching orchestrator
- Cross-team: other teams call DEVGUARD via A2A
- RL loop: prompt improves measurably over time

---

## Estimated Timeline

| Week | Focus | Hours | FTE |
|------|-------|-------|-----|
| 1 | Types, StateGraph, Agents | 14 | 2 |
| 2 | MCP servers, integrations | 10 | 1.25 |
| 3 | PPO, A2A, Docker, tests | 12 | 1.5 |
| **Total** | | **36** | **1.5 weeks** |

---

## Key Reference Documents

- **Agentic patterns:** `/Users/hariprasadtammineni/Downloads/agentic_impl_agent.html`
- **Architecture blueprint:** `DEVGUARD_AGENTIC_ARCHITECTURE.md`
- **Competitive analysis:** `COMPETITIVE_AGENT_ARCHITECTURE.md`
