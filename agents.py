"""
PRISM — 5 Specialist Agents
Each agent is async, calls MCP tools + Skills, emits a typed signal.
Agents never share state — all communication is via signals through the bus.
"""

import asyncio
import time
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent))

from shared_types import (
    AgentID, Severity, RiskVerdict, ComplianceVerdict,
    ToolCall, StressSignal, FundamentalVerdict, ContagionVerdict,
    ComplianceSignal, RecommendedAction, ActionPlan, ActionPriority,
)
from mcp_servers import mcp, ToolResult
from skills import skills


def _tool_call(result: ToolResult, tool_name: str, **kwargs) -> ToolCall:
    summary = str(result.data)[:120] + "..." if len(str(result.data)) > 120 else str(result.data)
    return ToolCall(tool_name=tool_name, args=kwargs, result_summary=summary, latency_ms=result.latency_ms)


# ══════════════════════════════════════════════════════════════════════════════
# AGENT 1: Portfolio Stress Scanner
# Scans all borrowers, emits StressSignal for any above severity threshold
# ══════════════════════════════════════════════════════════════════════════════

class StressScannerAgent:
    agent_id = AgentID.STRESS_SCANNER

    async def scan(self, borrower_id: Optional[str] = None, severity_min: int = 3) -> List[StressSignal]:
        """
        If borrower_id given: evaluate that borrower.
        If None: scan full portfolio and return all alerts above threshold.
        """
        signals = []

        if borrower_id:
            borrower_ids_to_check = [borrower_id]
        else:
            r = mcp.call("portfolio", "scan_portfolio_stress", severity_threshold=severity_min)
            borrower_ids_to_check = [a["borrower_id"] for a in r.data.get("alerts", [])]

        for bid in borrower_ids_to_check:
            signal = await self._evaluate_borrower(bid)
            if signal:
                signals.append(signal)

        return signals

    async def _evaluate_borrower(self, borrower_id: str) -> Optional[StressSignal]:
        tool_calls = []

        # T1: Get profile
        r1 = mcp.call("portfolio", "get_borrower_profile", borrower_id=borrower_id)
        tool_calls.append(_tool_call(r1, "portfolio_mcp.get_borrower_profile", borrower_id=borrower_id))
        if not r1.success:
            return None
        profile = r1.data

        # T2: DSCR history
        r2 = mcp.call("portfolio", "get_dscr_history", borrower_id=borrower_id, n_quarters=8)
        tool_calls.append(_tool_call(r2, "portfolio_mcp.get_dscr_history", borrower_id=borrower_id))

        # T3: Covenant status
        r3 = mcp.call("portfolio", "get_covenant_status", borrower_id=borrower_id)
        tool_calls.append(_tool_call(r3, "portfolio_mcp.get_covenant_status", borrower_id=borrower_id))

        # T4: Sector news sentiment
        r4 = mcp.call("notification", "get_sector_news", sector_code=profile["sector_code"], n=3)
        tool_calls.append(_tool_call(r4, "notification_mcp.get_sector_news", sector_code=profile["sector_code"]))

        dscr = profile["current_dscr"]
        hist = r2.data.get("history", []) if r2.success else []
        prev_dscr = hist[-2]["dscr"] if len(hist) >= 2 else dscr
        macro_sentiment = r4.data.get("avg_sentiment", -0.2) if r4.success else -0.2
        covenant = r3.data if r3.success else {}

        if dscr < 0.65:       severity = Severity.CRITICAL
        elif dscr < 0.75:     severity = Severity.HIGH
        elif dscr < 0.85:     severity = Severity.ELEVATED
        elif dscr < 1.0:      severity = Severity.MODERATE
        elif dscr < 1.1:      severity = Severity.LOW
        else:
            return None

        conviction = min(0.99, (1.0 - dscr) * 1.4 + abs(macro_sentiment) * 0.2)

        return StressSignal(
            agent_id=self.agent_id,
            borrower_id=borrower_id,
            company_name=profile["company_name"],
            sector_code=profile["sector_code"],
            conviction=round(conviction, 3),
            reasoning=(
                f"DSCR {dscr:.3f}× {'breaches' if dscr<0.75 else 'approaches'} "
                f"{0.75}× covenant. Delta vs prior quarter: {dscr-prev_dscr:+.3f}. "
                f"Sector sentiment: {macro_sentiment:+.2f}. "
                f"Quarters in warning: {covenant.get('quarters_in_warning', 0)}."
            ),
            tool_calls=tool_calls,
            severity=severity,
            dscr_current=dscr,
            dscr_prev=round(prev_dscr, 3),
            dscr_delta=round(dscr - prev_dscr, 3),
            icr_current=profile["current_icr"],
            leverage_current=profile["current_leverage"],
            quarters_warning=covenant.get("quarters_in_warning", 0),
            macro_sentiment=round(macro_sentiment, 3),
            loan_size_mm=profile["loan_size_mm"],
            supply_peer_count=0,
            skills_used=[],
        )


# ══════════════════════════════════════════════════════════════════════════════
# AGENT 2: Counterparty Deep-Dive Agent
# Produces structured credit memo for a flagged borrower
# ══════════════════════════════════════════════════════════════════════════════

class CounterpartyAgent:
    agent_id = AgentID.COUNTERPARTY

    async def analyse(self, stress_signal: StressSignal,
                      all_borrowers: List[Dict]) -> FundamentalVerdict:
        tool_calls = []
        bid = stress_signal.borrower_id

        # T1: Full profile
        r1 = mcp.call("portfolio", "get_borrower_profile", borrower_id=bid)
        tool_calls.append(_tool_call(r1, "portfolio_mcp.get_borrower_profile", borrower_id=bid))
        profile = r1.data

        # T2: DSCR trend analysis
        r2 = mcp.call("credit", "calc_dscr_trend", borrower_id=bid)
        tool_calls.append(_tool_call(r2, "credit_analysis_mcp.calc_dscr_trend", borrower_id=bid))

        # T3: RAG search — risk factors section
        r3 = mcp.call("credit", "rag_search_filings", borrower_id=bid, query_section="risk_factors")
        tool_calls.append(_tool_call(r3, "credit_analysis_mcp.rag_search_filings", borrower_id=bid))

        # T4: Peer cohort comparison
        r4 = mcp.call("credit", "get_peer_cohort", sector_code=stress_signal.sector_code, size_band="MID")
        tool_calls.append(_tool_call(r4, "credit_analysis_mcp.get_peer_cohort", sector_code=stress_signal.sector_code))

        # T5: Expected loss in stress scenario
        r5 = mcp.call("credit", "calc_expected_loss", borrower_id=bid, scenario="stress")
        tool_calls.append(_tool_call(r5, "credit_analysis_mcp.calc_expected_loss", borrower_id=bid))

        # T6: Sector news
        r6 = mcp.call("notification", "get_sector_news", sector_code=stress_signal.sector_code, n=3)
        tool_calls.append(_tool_call(r6, "notification_mcp.get_sector_news"))

        # SKILL: Credit Scoring Framework
        borrower_full = next((b for b in all_borrowers if b["borrower_id"] == bid), profile)
        macro_sent = r6.data.get("avg_sentiment", -0.3) if r6.success else -0.3
        peer_avg_dscr = r4.data.get("avg_dscr", 1.4) if r4.success else 1.4

        skill_result = skills.credit_scoring.score(
            borrower_full, peer_avg_dscr=peer_avg_dscr, macro_sentiment=macro_sent
        )
        score_data = skill_result.output

        trend_data = r2.data if r2.success else {}
        trend = trend_data.get("trend", "unknown")
        qtb   = trend_data.get("quarters_to_breach")

        # Recommendation logic
        score = score_data["score"]
        dscr  = stress_signal.dscr_current
        if score < 35 or dscr < 0.65:
            recommendation = "DOWNGRADE_WATCHLIST"
        elif score < 50 or dscr < 0.80:
            recommendation = "WATCHLIST"
        elif score < 65:
            recommendation = "MAINTAIN_ENHANCED_MONITORING"
        else:
            recommendation = "MAINTAIN"

        prev_score = min(100, score + abs(stress_signal.dscr_delta) * 15)
        el_data = r5.data if r5.success else {}

        key_risks = []
        if borrower_full.get("oem_dependency_pct", 30) > 50:
            key_risks.append(f"Customer concentration: {borrower_full['oem_dependency_pct']:.0f}% revenue from top-2 customers")
        if dscr < 0.90:
            key_risks.append(f"Covenant proximity: DSCR {dscr:.2f}× vs {0.75}× threshold")
        if stress_signal.leverage_current > 4:
            key_risks.append(f"Elevated leverage: {stress_signal.leverage_current:.1f}× net debt/EBITDA")
        if trend == "deteriorating":
            key_risks.append(f"Negative DSCR trend: {trend_data.get('slope_per_quarter',0):+.3f}/quarter")
        if qtb:
            key_risks.append(f"Projected covenant breach in {qtb} quarters at current rate")

        peer_comparison = (
            f"Peer average DSCR: {peer_avg_dscr:.2f}× vs borrower {dscr:.2f}× "
            f"({'below' if dscr < peer_avg_dscr else 'above'} peer median). "
            f"Peer avg credit score: {r4.data.get('avg_credit_score', 60):.0f}/100 vs borrower {score:.0f}/100."
        ) if r4.success else "Peer comparison unavailable"

        conviction = max(0.4, min(0.97, 0.6 + (1 - score/100) * 0.5))

        return FundamentalVerdict(
            agent_id=self.agent_id,
            borrower_id=bid,
            company_name=stress_signal.company_name,
            sector_code=stress_signal.sector_code,
            conviction=round(conviction, 3),
            reasoning=f"{skill_result.explanation} Trend: {trend}. {peer_comparison}",
            tool_calls=tool_calls,
            skills_used=[skills.credit_scoring.name],
            credit_score=score,
            credit_score_prev=round(prev_score, 1),
            credit_quality=score_data["rating"],
            pd_estimate=score_data.get("pd_estimate", borrower_full.get("pd_estimate", 0.05)),
            lgd_estimate=borrower_full.get("lgd_estimate", 0.45),
            expected_loss_mm=el_data.get("expected_loss_mm", 0),
            key_risks=key_risks,
            peer_comparison=peer_comparison,
            recommendation=recommendation,
        )


# ══════════════════════════════════════════════════════════════════════════════
# AGENT 3: Sector Contagion Agent
# Maps downstream supply chain risk propagation
# ══════════════════════════════════════════════════════════════════════════════

class ContagionAgent:
    agent_id = AgentID.CONTAGION

    async def analyse(self, stress_signal: StressSignal,
                      all_borrowers: List[Dict]) -> ContagionVerdict:
        tool_calls = []
        bid = stress_signal.borrower_id
        sector = stress_signal.sector_code

        # T1: Get supply chain peers
        r1 = mcp.call("portfolio", "get_supply_chain_peers", borrower_id=bid)
        tool_calls.append(_tool_call(r1, "portfolio_mcp.get_supply_chain_peers", borrower_id=bid))

        # T2: Sector-level exposure
        r2 = mcp.call("portfolio", "get_sector_exposure", sector_code=sector)
        tool_calls.append(_tool_call(r2, "portfolio_mcp.get_sector_exposure", sector_code=sector))

        # T3: Concentration check
        r3 = mcp.call("risk", "calc_concentration_risk", sector_code=sector)
        tool_calls.append(_tool_call(r3, "risk_mcp.calc_concentration_risk", sector_code=sector))

        # T4: Rate shock scenario on sector
        r4 = mcp.call("risk", "scenario_rate_shock", sector_code=sector, shock_bps=200)
        tool_calls.append(_tool_call(r4, "risk_mcp.scenario_rate_shock", sector_code=sector))

        # SKILL: Contagion modelling
        skill_result = skills.contagion.model(
            seed_borrower_id=bid,
            all_borrowers=all_borrowers,
            max_depth=2,
        )
        contagion_data = skill_result.output

        affected = contagion_data.get("affected_borrowers", [])
        total_exp = contagion_data.get("total_exposure_mm", 0)
        heatmap   = contagion_data.get("sector_heatmap", {})
        sector_pct = r3.data.get("concentration_pct", 0) if r3.success else 0
        shock_exposure = r4.data.get("new_breach_exposure_mm", 0) if r4.success else 0

        conviction = min(0.95, 0.5 + len(affected) * 0.05 + total_exp / 5000)

        return ContagionVerdict(
            agent_id=self.agent_id,
            borrower_id=bid,
            company_name=stress_signal.company_name,
            sector_code=sector,
            conviction=round(conviction, 3),
            reasoning=skill_result.explanation + f" Sector concentration: {sector_pct:.1f}%. Rate shock new breach exposure: ${shock_exposure:,.0f}M.",
            tool_calls=tool_calls,
            skills_used=[skills.contagion.name],
            affected_borrowers=affected[:10],
            total_contagion_mm=round(total_exp, 1),
            sector_concentration_pct=round(sector_pct, 2),
            heatmap_data=heatmap,
            cascade_depth=2,
        )


# ══════════════════════════════════════════════════════════════════════════════
# AGENT 4: Regulatory Compliance Agent
# Checks Basel III and JPMC internal policy limits
# ══════════════════════════════════════════════════════════════════════════════

class ComplianceAgent:
    agent_id = AgentID.COMPLIANCE

    async def check(self, stress_signal: StressSignal) -> ComplianceSignal:
        tool_calls = []
        bid    = stress_signal.borrower_id
        sector = stress_signal.sector_code

        # T1: Basel III single-name check
        r1 = mcp.call("regulatory", "check_basel3_limits", borrower_id=bid)
        tool_calls.append(_tool_call(r1, "regulatory_mcp.check_basel3_limits", borrower_id=bid))

        # T2: Sector concentration
        r2 = mcp.call("regulatory", "check_concentration_rules", sector_code=sector)
        tool_calls.append(_tool_call(r2, "regulatory_mcp.check_concentration_rules", sector_code=sector))

        # T3: JPMC policy thresholds
        r3 = mcp.call("regulatory", "get_policy_thresholds", lob="CIB")
        tool_calls.append(_tool_call(r3, "regulatory_mcp.get_policy_thresholds"))

        # T4: Single-name exposure detail
        r4 = mcp.call("risk", "calc_single_name_exposure", borrower_id=bid)
        tool_calls.append(_tool_call(r4, "risk_mcp.calc_single_name_exposure", borrower_id=bid))

        b3_data    = r1.data if r1.success else {}
        conc_data  = r2.data if r2.success else {}
        pol_data   = r3.data.get("thresholds", {}) if r3.success else {}
        exp_data   = r4.data if r4.success else {}

        single_name_pct    = exp_data.get("pct_of_cet1", 0)
        sector_conc_pct    = conc_data.get("current_pct", 0)
        sector_status      = conc_data.get("status", "PASS")
        b3_status          = b3_data.get("status", "PASS")

        # Determine overall compliance verdict
        flags = []
        if sector_status == "BREACH" or b3_status == "BREACH":
            verdict = ComplianceVerdict.BREACH
            flags.append(f"Hard limit breached: {sector_status or b3_status}")
        elif sector_status == "WARN" or b3_status == "WARN":
            verdict = ComplianceVerdict.WARN
            if sector_status == "WARN":
                flags.append(f"Sector concentration {sector_conc_pct:.1f}% approaching {pol_data.get('sector_concentration',10)}% limit")
        else:
            verdict = ComplianceVerdict.PASS

        # Additional policy flags
        dscr = stress_signal.dscr_current
        if dscr < pol_data.get("watchlist_trigger_dscr", 1.0):
            flags.append(f"DSCR {dscr:.2f}× triggers mandatory watchlist review per CIB policy")
        if stress_signal.loan_size_mm > pol_data.get("credit_committee_threshold_mm", 500):
            flags.append(f"Exposure ${stress_signal.loan_size_mm:,.0f}M > ${pol_data.get('credit_committee_threshold_mm',500)}M credit committee threshold")

        conviction = 0.94  # Compliance checks are deterministic

        return ComplianceSignal(
            agent_id=self.agent_id,
            borrower_id=bid,
            company_name=stress_signal.company_name,
            sector_code=sector,
            conviction=conviction,
            reasoning=(
                f"Basel III: {b3_status} ({single_name_pct:.2f}% CET1). "
                f"Sector: {sector_status} ({sector_conc_pct:.1f}% of portfolio). "
                f"DSCR {dscr:.2f}× {'breaches' if dscr<0.75 else 'approaches'} watchlist trigger."
            ),
            tool_calls=tool_calls,
            verdict=verdict,
            single_name_pct=round(single_name_pct, 3),
            single_name_limit=3.0,
            sector_concentration_pct=round(sector_conc_pct, 2),
            sector_limit=10.0,
            basel3_compliant=b3_status == "PASS",
            internal_policy_flags=flags,
            remediation_required=verdict != ComplianceVerdict.PASS,
        )


# ══════════════════════════════════════════════════════════════════════════════
# AGENT 5: Action Recommendation Agent
# Synthesises all verdicts into a prioritised action plan
# ══════════════════════════════════════════════════════════════════════════════

class ActionAgent:
    agent_id = AgentID.ACTION

    async def recommend(
        self,
        stress_signal: StressSignal,
        fundamental: FundamentalVerdict,
        contagion: ContagionVerdict,
        compliance: ComplianceSignal,
        borrower_full: Dict,
    ) -> ActionPlan:
        tool_calls = []

        # T1: Rate shock scenario for 200bps
        r1 = mcp.call("risk", "scenario_rate_shock",
                       sector_code=stress_signal.sector_code, shock_bps=200)
        tool_calls.append(_tool_call(r1, "risk_mcp.scenario_rate_shock"))

        # SKILL: Action sizing
        action_result = skills.action_sizing.size_action(
            borrower_data=borrower_full,
            credit_score=fundamental.credit_score,
            compliance_verdict=compliance.verdict.value,
            contagion_exposure_mm=contagion.total_contagion_mm,
        )
        actions_raw = action_result.output["actions"]

        actions = [RecommendedAction(
            priority=ActionPriority(a["priority"]),
            action=a["action"], owner=a["owner"],
            deadline=a["deadline"], rationale=a["rationale"],
        ) for a in actions_raw]

        # Determine risk verdict from weighted signals
        risk_score = action_result.output["risk_score"]
        if compliance.verdict == ComplianceVerdict.BREACH or risk_score > 80:
            risk_verdict = RiskVerdict.VETO
        elif compliance.verdict == ComplianceVerdict.WARN or risk_score > 55:
            risk_verdict = RiskVerdict.WARN
        else:
            risk_verdict = RiskVerdict.APPROVE

        scenario_impact = r1.data.get("new_breach_exposure_mm", 0) if r1.success else 0

        # SKILL: Narrative
        narrative_result = skills.narrative.generate_executive_summary(
            borrower_data=borrower_full,
            credit_score=fundamental.credit_score,
            credit_rating=fundamental.credit_quality,
            contagion_count=len(contagion.affected_borrowers),
            contagion_exposure_mm=contagion.total_contagion_mm,
            compliance_verdict=compliance.verdict.value,
            action_count=len(actions),
            risk_verdict=risk_verdict.value,
            scenario_impact_mm=scenario_impact,
        )

        conviction = min(0.97, (
            stress_signal.conviction * 0.20 +
            fundamental.conviction * 0.35 +
            contagion.conviction * 0.25 +
            compliance.conviction * 0.20
        ))

        return ActionPlan(
            agent_id=self.agent_id,
            borrower_id=stress_signal.borrower_id,
            company_name=stress_signal.company_name,
            sector_code=stress_signal.sector_code,
            conviction=round(conviction, 3),
            reasoning=narrative_result.output["alert_text"],
            tool_calls=tool_calls,
            skills_used=[skills.action_sizing.name, skills.narrative.name],
            actions=actions,
            risk_score=round(risk_score, 1),
            risk_verdict=risk_verdict,
            scenario_200bps_impact_mm=round(scenario_impact, 1),
            executive_summary=narrative_result.output["executive_summary"],
        )
