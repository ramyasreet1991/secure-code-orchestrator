"""
PRISM — Shared Types & Message Bus
All agent-to-agent messages extend BaseSignal.
The MessageBus routes signals between agents and maintains the audit trail.
"""

import uuid
import asyncio
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ── Enums ──────────────────────────────────────────────────────────────────────

class AgentID(str, Enum):
    ORCHESTRATOR   = "orchestrator"
    STRESS_SCANNER = "stress_scanner"
    COUNTERPARTY   = "counterparty_deep_dive"
    CONTAGION      = "sector_contagion"
    COMPLIANCE     = "regulatory_compliance"
    ACTION         = "action_recommendation"

class Severity(int, Enum):
    LOW      = 1
    MODERATE = 2
    ELEVATED = 3
    HIGH     = 4
    CRITICAL = 5

class RiskVerdict(str, Enum):
    APPROVE = "APPROVE"
    WARN    = "WARN"
    VETO    = "VETO"

class ComplianceVerdict(str, Enum):
    PASS   = "PASS"
    WARN   = "WARN"
    BREACH = "BREACH"

class ActionPriority(str, Enum):
    IMMEDIATE = "IMMEDIATE"   # < 24 hours
    THIS_WEEK = "THIS_WEEK"   # < 7 days
    MONITOR   = "MONITOR"     # ongoing watch


# ── Base signal (all agents extend this) ───────────────────────────────────────

class ToolCall(BaseModel):
    tool_name: str
    args: Dict[str, Any]
    result_summary: str
    latency_ms: int

class BaseSignal(BaseModel):
    signal_id:     str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    agent_id:      AgentID
    borrower_id:   str
    company_name:  str
    sector_code:   str
    timestamp:     str = Field(default_factory=lambda: datetime.now().isoformat())
    conviction:    float = Field(ge=0.0, le=1.0)
    reasoning:     str
    tool_calls:    List[ToolCall] = []
    ttl_seconds:   int = 300
    skills_used:   List[str] = []


# ── Per-agent signal types ─────────────────────────────────────────────────────

class StressSignal(BaseSignal):
    agent_id:          AgentID = AgentID.STRESS_SCANNER
    severity:          Severity
    dscr_current:      float
    dscr_prev:         float
    dscr_delta:        float
    icr_current:       float
    leverage_current:  float
    quarters_warning:  int
    macro_sentiment:   float       # from news sentiment index
    loan_size_mm:      float
    supply_peer_count: int

class FundamentalVerdict(BaseSignal):
    agent_id:          AgentID = AgentID.COUNTERPARTY
    credit_score:      float        # 0–100
    credit_score_prev: float
    credit_quality:    str
    pd_estimate:       float
    lgd_estimate:      float
    expected_loss_mm:  float
    key_risks:         List[str]
    peer_comparison:   str
    recommendation:    str          # DOWNGRADE / MAINTAIN / UPGRADE / WATCHLIST

class ContagionVerdict(BaseSignal):
    agent_id:           AgentID = AgentID.CONTAGION
    affected_borrowers: List[Dict]  # [{borrower_id, company_name, exposure_mm, risk_level}]
    total_contagion_mm: float
    sector_concentration_pct: float
    heatmap_data:       Dict        # sector → stress_score
    cascade_depth:      int         # hops in supply chain graph

class ComplianceSignal(BaseSignal):
    agent_id:               AgentID = AgentID.COMPLIANCE
    verdict:                ComplianceVerdict
    single_name_pct:        float
    single_name_limit:      float
    sector_concentration_pct: float
    sector_limit:           float
    basel3_compliant:       bool
    internal_policy_flags:  List[str]
    remediation_required:   bool

class RecommendedAction(BaseModel):
    priority:    ActionPriority
    action:      str
    owner:       str
    deadline:    str
    rationale:   str

class ActionPlan(BaseSignal):
    agent_id:      AgentID = AgentID.ACTION
    actions:       List[RecommendedAction]
    risk_score:    float          # 0–100 composite
    risk_verdict:  RiskVerdict
    scenario_200bps_impact_mm: float
    executive_summary: str

class RiskDecision(BaseModel):
    """Final output from Orchestrator to credit officer."""
    decision_id:    str = Field(default_factory=lambda: f"PRZ-{datetime.now().strftime('%Y%m%d')}-{str(uuid.uuid4())[:6].upper()}")
    borrower_id:    str
    company_name:   str
    sector_name:    str
    timestamp:      str = Field(default_factory=lambda: datetime.now().isoformat())
    # Weighted consensus
    consensus_score:    float
    risk_verdict:       RiskVerdict
    severity:           Severity
    # Agent verdicts
    stress_signal:      Optional[StressSignal]    = None
    fundamental_verdict:Optional[FundamentalVerdict] = None
    contagion_verdict:  Optional[ContagionVerdict]= None
    compliance_signal:  Optional[ComplianceSignal]= None
    action_plan:        Optional[ActionPlan]      = None
    # Complete audit trail
    total_tool_calls:   int = 0
    total_latency_ms:   int = 0
    audit_trail:        List[Dict] = []


# ── In-memory message bus ──────────────────────────────────────────────────────

class MessageBus:
    """
    Async pub/sub message bus for agent-to-agent communication.
    Maintains complete audit trail of all signals.
    """
    def __init__(self):
        self._queues:     Dict[AgentID, asyncio.Queue] = {}
        self._audit_log:  List[Dict] = []
        self._listeners:  List[asyncio.Queue] = []   # for dashboard SSE

    def register(self, agent_id: AgentID) -> asyncio.Queue:
        q = asyncio.Queue()
        self._queues[agent_id] = q
        return q

    async def publish(self, target: AgentID, signal: BaseSignal):
        entry = {
            "ts": datetime.now().isoformat(),
            "from": signal.agent_id,
            "to": target,
            "signal_type": signal.__class__.__name__,
            "signal_id": signal.signal_id,
            "borrower_id": signal.borrower_id,
            "conviction": signal.conviction,
        }
        self._audit_log.append(entry)
        # Push to dashboard listeners (SSE)
        for lq in self._listeners:
            await lq.put(entry)
        if target in self._queues:
            await self._queues[target].put(signal)

    def subscribe_dashboard(self) -> asyncio.Queue:
        q = asyncio.Queue()
        self._listeners.append(q)
        return q

    def unsubscribe_dashboard(self, q: asyncio.Queue):
        self._listeners = [l for l in self._listeners if l is not q]

    @property
    def audit_log(self) -> List[Dict]:
        return self._audit_log

# Global bus instance
bus = MessageBus()
