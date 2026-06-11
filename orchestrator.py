"""
PRISM — Orchestrator Agent
Routes StressSignals, fans out to 3 agents in parallel (max 12s),
resolves conflicts via weighted consensus, produces RiskDecision.
Maintains complete audit trail of every tool call and agent message.
"""

import asyncio
import time
import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from shared_types import (
    AgentID, Severity, RiskVerdict,
    StressSignal, FundamentalVerdict, ContagionVerdict,
    ComplianceSignal, ActionPlan, RiskDecision,
)
from agents import (
    StressScannerAgent, CounterpartyAgent,
    ContagionAgent, ComplianceAgent, ActionAgent,
)
from mcp_servers import mcp

# Agent conviction weights in consensus formula
AGENT_WEIGHTS = {
    AgentID.STRESS_SCANNER: 0.15,
    AgentID.COUNTERPARTY:   0.35,
    AgentID.CONTAGION:      0.25,
    AgentID.COMPLIANCE:     0.25,
}
CONSENSUS_THRESHOLD = 0.55   # minimum weighted score to proceed to ActionPlan


class PRISMOrchestrator:
    """
    The central intelligence of PRISM.
    Coordinates all agents, handles timeouts, resolves conflicts.
    """

    def __init__(self, all_borrowers: List[Dict]):
        self.all_borrowers    = all_borrowers
        self.scanner          = StressScannerAgent()
        self.counterparty     = CounterpartyAgent()
        self.contagion_agent  = ContagionAgent()
        self.compliance_agent = ComplianceAgent()
        self.action_agent     = ActionAgent()
        self._decisions: List[RiskDecision] = []
        self._live_events: List[Dict] = []

    def _emit(self, event: Dict):
        """Emit a live event for dashboard SSE streaming."""
        event["ts"] = datetime.now().isoformat()
        self._live_events.append(event)

    async def process_stress_signal(
        self,
        stress_signal: StressSignal,
        timeout_seconds: float = 12.0,
    ) -> RiskDecision:
        """
        Full orchestration workflow for a single stress signal.
        Steps:
          1. Fan out to Counterparty + Contagion + Compliance in parallel
          2. Compute weighted consensus score
          3. If consensus >= threshold: invoke Action agent
          4. Package RiskDecision with full audit trail
        """
        t_start = time.time()
        bid = stress_signal.borrower_id
        borrower_full = next((b for b in self.all_borrowers if b["borrower_id"] == bid), {})

        self._emit({"type": "workflow_start", "borrower_id": bid,
                    "company": stress_signal.company_name, "severity": stress_signal.severity})

        # ── Step 1: Parallel fan-out ──────────────────────────────────────────
        self._emit({"type": "fan_out", "agents": ["counterparty", "contagion", "compliance"]})

        async def safe_run(coro, name: str):
            try:
                return await asyncio.wait_for(coro, timeout=timeout_seconds)
            except asyncio.TimeoutError:
                self._emit({"type": "agent_timeout", "agent": name})
                return None
            except Exception as e:
                self._emit({"type": "agent_error", "agent": name, "error": str(e)})
                return None

        results = await asyncio.gather(
            safe_run(self.counterparty.analyse(stress_signal, self.all_borrowers), "counterparty"),
            safe_run(self.contagion_agent.analyse(stress_signal, self.all_borrowers), "contagion"),
            safe_run(self.compliance_agent.check(stress_signal), "compliance"),
        )

        fundamental: Optional[FundamentalVerdict] = results[0]
        contagion:   Optional[ContagionVerdict]   = results[1]
        compliance:  Optional[ComplianceSignal]   = results[2]

        for name, result in [("counterparty", fundamental), ("contagion", contagion), ("compliance", compliance)]:
            self._emit({"type": "agent_complete", "agent": name,
                        "conviction": getattr(result, "conviction", None) if result else None,
                        "success": result is not None})

        # ── Step 2: Weighted consensus ────────────────────────────────────────
        scored_agents = {}
        if fundamental:
            scored_agents[AgentID.COUNTERPARTY] = fundamental.conviction
        if contagion:
            scored_agents[AgentID.CONTAGION]    = contagion.conviction
        if compliance:
            scored_agents[AgentID.COMPLIANCE]   = compliance.conviction
        scored_agents[AgentID.STRESS_SCANNER]   = stress_signal.conviction

        total_weight = sum(AGENT_WEIGHTS[a] for a in scored_agents)
        consensus = sum(
            scored_agents[a] * AGENT_WEIGHTS[a]
            for a in scored_agents
        ) / max(total_weight, 0.01)

        self._emit({"type": "consensus", "score": round(consensus, 3),
                    "threshold": CONSENSUS_THRESHOLD, "proceed": consensus >= CONSENSUS_THRESHOLD})

        # ── Step 3: Action agent (if consensus passes) ────────────────────────
        action_plan: Optional[ActionPlan] = None
        if consensus >= CONSENSUS_THRESHOLD and fundamental and contagion and compliance:
            action_plan = await safe_run(
                self.action_agent.recommend(
                    stress_signal, fundamental, contagion, compliance, borrower_full
                ), "action"
            )
            if action_plan:
                self._emit({"type": "action_plan", "risk_verdict": action_plan.risk_verdict,
                             "action_count": len(action_plan.actions),
                             "risk_score": action_plan.risk_score})

        # ── Step 4: Determine final verdict ───────────────────────────────────
        quorum_met = len(scored_agents) >= 3
        if action_plan:
            final_verdict = action_plan.risk_verdict
        elif compliance and compliance.verdict.value == "BREACH":
            final_verdict = RiskVerdict.VETO
        elif not quorum_met or compliance is None:
            final_verdict = RiskVerdict.WARN
        elif consensus > 0.70:
            final_verdict = RiskVerdict.WARN
        else:
            final_verdict = RiskVerdict.APPROVE

        # ── Step 5: Audit trail ───────────────────────────────────────────────
        all_tool_calls = []
        all_tool_calls += [tc.dict() for tc in stress_signal.tool_calls]
        for agent_result in [fundamental, contagion, compliance, action_plan]:
            if agent_result:
                all_tool_calls += [tc.dict() for tc in agent_result.tool_calls]

        total_latency = int((time.time() - t_start) * 1000)

        # Log regulatory audit event
        mcp.call("regulatory", "log_audit_event",
                  decision_id=f"PRZ-{bid[-6:]}",
                  event={"timestamp": datetime.now().isoformat(),
                         "borrower_id": bid, "verdict": final_verdict.value})

        # Push notification
        mcp.call("notification", "push_risk_alert",
                  decision_id=f"PRZ-{bid[-6:]}",
                  summary=action_plan.reasoning if action_plan else f"Stress detected: {stress_signal.company_name}",
                  severity=stress_signal.severity.value,
                  borrower_id=bid)

        decision = RiskDecision(
            borrower_id=bid,
            company_name=stress_signal.company_name,
            sector_name=borrower_full.get("sector_name", stress_signal.sector_code),
            consensus_score=round(consensus, 3),
            risk_verdict=final_verdict,
            severity=stress_signal.severity,
            stress_signal=stress_signal,
            fundamental_verdict=fundamental,
            contagion_verdict=contagion,
            compliance_signal=compliance,
            action_plan=action_plan,
            total_tool_calls=len(all_tool_calls),
            total_latency_ms=total_latency,
            audit_trail=all_tool_calls,
        )

        self._decisions.append(decision)
        self._emit({"type": "decision_complete", "decision_id": decision.decision_id,
                    "verdict": final_verdict.value, "latency_ms": total_latency,
                    "consensus_score": round(consensus, 3)})
        return decision

    async def run_portfolio_scan(
        self,
        severity_min: int = 4,
        max_decisions: int = 5,
    ) -> List[RiskDecision]:
        """Scan full portfolio and process top N stress signals."""
        self._emit({"type": "portfolio_scan_start", "severity_min": severity_min})

        stress_signals = await self.scanner.scan(severity_min=severity_min)
        stress_signals.sort(key=lambda s: (-s.severity.value, -s.loan_size_mm))
        top_signals = stress_signals[:max_decisions]

        self._emit({"type": "scan_complete", "signals_found": len(stress_signals),
                    "processing": len(top_signals)})

        decisions = []
        for sig in top_signals:
            decision = await self.process_stress_signal(sig)
            decisions.append(decision)

        return decisions

    async def inject_and_process(self, borrower_id: str, new_dscr: float) -> RiskDecision:
        """Demo function: inject a stress event and immediately orchestrate."""
        # Update borrower DSCR in the in-memory dataset
        for b in self.all_borrowers:
            if b["borrower_id"] == borrower_id:
                b["current_dscr"] = new_dscr
                b["financials"][-1]["dscr"] = new_dscr
                b["covenant_status"]["is_dscr_breach"] = new_dscr < 0.75
                b["covenant_status"]["is_dscr_warning"] = 0.75 <= new_dscr < 0.90
                b["stress_arc"] = "accelerated_stress" if new_dscr < 0.75 else "early_deterioration"
                break

        # Scan that specific borrower
        signals = await self.scanner.scan(borrower_id=borrower_id)
        if not signals:
            raise ValueError(f"No stress signal generated for {borrower_id} at DSCR={new_dscr}")

        return await self.process_stress_signal(signals[0])

    @property
    def decisions(self) -> List[RiskDecision]:
        return self._decisions

    @property
    def live_events(self) -> List[Dict]:
        return self._live_events
