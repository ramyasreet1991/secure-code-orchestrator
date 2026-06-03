"""
PRISM — Skills Library
4 reusable reasoning modules callable by any agent.
Skills encapsulate domain logic; agents call skills like tools.
"""

import math
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass


@dataclass
class SkillResult:
    skill_name: str
    output: Any
    explanation: str
    confidence: float   # 0.0–1.0


# ══════════════════════════════════════════════════════════════════════════════
# SKILL 1: Credit Scoring Framework (15-factor, 0–100)
# Mirrors Ramya's HEDGE_FUND_STOCK_ANALYSIS_FRAMEWORK
# ══════════════════════════════════════════════════════════════════════════════

class CreditScoringSkill:
    """
    15-factor credit analysis framework.
    Outputs a structured score 0–100 with per-factor breakdown.
    Any agent can invoke this for consistent credit assessment.
    """
    name = "credit_scoring_skill"

    FACTOR_WEIGHTS = {
        # Business quality (30)
        "revenue_stability":      5,
        "margin_quality":         5,
        "customer_diversification": 5,
        "competitive_position":   5,
        "sector_outlook":         5,
        "management_track_record":5,
        # Financial health (40)
        "dscr_level":             8,
        "dscr_trend":             7,
        "leverage_ratio":         7,
        "icr_headroom":           6,
        "cash_flow_quality":      6,
        "covenant_headroom":      6,
        # Risk factors (20)
        "macro_sensitivity":      5,
        "concentration_risk":     5,
        "stress_arc_signal":      10,
        # Momentum (10)
        "recovery_momentum":      10,
    }

    def score(self, borrower_data: Dict, peer_avg_dscr: float = 1.4,
              macro_sentiment: float = -0.3) -> SkillResult:
        dscr = borrower_data["current_dscr"]
        icr  = borrower_data["current_icr"]
        lev  = borrower_data["current_leverage"]
        arc  = borrower_data["stress_arc"]
        oem  = borrower_data.get("oem_dependency_pct", 30)
        fins = borrower_data.get("financials", [])

        margins = [f["ebitda_margin"] for f in fins] if fins else [0.1]
        margin_std = (max(margins) - min(margins)) if len(margins) > 1 else 0
        dscr_series = [f["dscr"] for f in fins] if fins else [dscr]
        dscr_trend = (dscr_series[-1] - dscr_series[0]) / max(len(dscr_series), 1)

        def clamp(v, lo=0, hi=1): return max(lo, min(hi, v))

        raw = {
            "revenue_stability":        clamp(1 - margin_std * 3),
            "margin_quality":           clamp(margins[-1] / 0.25 if margins else 0.5),
            "customer_diversification": clamp(1 - oem / 100),
            "competitive_position":     0.60,  # sector-calibrated default
            "sector_outlook":           clamp(0.5 + macro_sentiment * 0.5),
            "management_track_record":  0.55,
            "dscr_level":               clamp((dscr - 0.5) / 1.3),
            "dscr_trend":               clamp(0.5 + dscr_trend * 5),
            "leverage_ratio":           clamp(1 - lev / 8),
            "icr_headroom":             clamp((icr - 2) / 6),
            "cash_flow_quality":        clamp(dscr * 0.6),
            "covenant_headroom":        clamp((dscr - 0.75) / 0.75),
            "macro_sensitivity":        clamp(0.5 + macro_sentiment * 0.4),
            "concentration_risk":       clamp(1 - oem / 80),
            "stress_arc_signal":        {"stable": 0.85, "recovery": 0.60,
                                          "early_deterioration": 0.30, "accelerated_stress": 0.05}.get(arc, 0.5),
            "recovery_momentum":        clamp(0.5 + dscr_trend * 8),
        }

        total = sum(raw[f] * w for f, w in self.FACTOR_WEIGHTS.items())
        max_possible = sum(self.FACTOR_WEIGHTS.values())
        score = round(total / max_possible * 100, 1)

        rating = ("AAA" if score>=92 else "AA" if score>=85 else "A" if score>=75
                  else "BBB" if score>=65 else "BB" if score>=52 else "B" if score>=38 else "CCC")
        verdict = ("Elite" if score>=90 else "High Conviction" if score>=80
                   else "Good" if score>=70 else "Selective" if score>=60 else "Avoid")
        pd_map = {"AAA":0.001,"AA":0.002,"A":0.005,"BBB":0.012,"BB":0.030,"B":0.080,"CCC":0.200}
        pd_estimate = pd_map.get(rating, 0.05)

        explanation = (
            f"Score {score}/100 ({rating} — {verdict}). "
            f"DSCR {dscr:.2f}× {'above' if dscr>0.9 else 'below'} warning threshold. "
            f"Leverage {lev:.1f}× {'acceptable' if lev<4 else 'elevated'}. "
            f"Stress arc: {arc.replace('_',' ')}. "
            f"Customer concentration {oem:.0f}% is {'high risk' if oem>60 else 'manageable'}."
        )

        return SkillResult(
            skill_name=self.name,
            output={"score": score, "rating": rating, "verdict": verdict,
                    "pd_estimate": pd_estimate,
                    "factor_scores": {f: round(raw[f]*100, 1) for f in raw},
                    "factor_weights": self.FACTOR_WEIGHTS},
            explanation=explanation,
            confidence=0.87 if len(fins) >= 8 else 0.72,
        )


# ══════════════════════════════════════════════════════════════════════════════
# SKILL 2: Contagion Modelling (graph propagation)
# ══════════════════════════════════════════════════════════════════════════════

class ContagionSkill:
    """
    BFS/DFS propagation of credit stress through supply-chain graph.
    Returns affected borrowers ranked by exposure and proximity.
    """
    name = "contagion_skill"

    def model(self, seed_borrower_id: str, all_borrowers: List[Dict],
              max_depth: int = 2, stress_threshold: float = 0.85) -> SkillResult:
        id_map = {b["borrower_id"]: b for b in all_borrowers}
        seed   = id_map.get(seed_borrower_id)
        if not seed:
            return SkillResult(self.name, {}, "Seed borrower not found", 0.0)

        visited   = {seed_borrower_id}
        affected  = []
        queue     = [(seed_borrower_id, 0, 1.0)]   # (id, depth, transmission_prob)

        while queue:
            bid, depth, prob = queue.pop(0)
            b = id_map.get(bid)
            if not b or depth > max_depth:
                continue
            for peer_id in b.get("supply_chain_peers", []):
                if peer_id in visited:
                    continue
                visited.add(peer_id)
                peer = id_map.get(peer_id)
                if not peer:
                    continue
                # Transmission decays with depth and peer DSCR buffer
                dscr_buffer = max(0, peer["current_dscr"] - 0.75)
                transmission = prob * stress_threshold * (1 - dscr_buffer * 0.3)
                risk_level = ("HIGH" if transmission > 0.6 else "MEDIUM" if transmission > 0.3 else "LOW")
                affected.append({
                    "borrower_id":      peer_id,
                    "company_name":     peer["company_name"],
                    "sector_code":      peer["sector_code"],
                    "loan_size_mm":     peer["loan_size_mm"],
                    "current_dscr":     peer["current_dscr"],
                    "transmission_prob": round(transmission, 3),
                    "depth":            depth + 1,
                    "risk_level":       risk_level,
                    "already_stressed": peer["stress_arc"] in ["accelerated_stress", "early_deterioration"],
                })
                if depth + 1 < max_depth:
                    queue.append((peer_id, depth + 1, transmission))

        affected.sort(key=lambda x: (-x["transmission_prob"], -x["loan_size_mm"]))
        total_exposure = sum(a["loan_size_mm"] for a in affected)
        high_risk = [a for a in affected if a["risk_level"] == "HIGH"]

        # Sector heatmap
        from collections import defaultdict
        heatmap = defaultdict(float)
        for a in affected:
            heatmap[a["sector_code"]] = max(heatmap[a["sector_code"]], a["transmission_prob"])

        explanation = (
            f"Contagion from {seed['company_name']}: {len(affected)} borrowers affected "
            f"across {len(heatmap)} sectors. Total secondary exposure: ${total_exposure:,.0f}M. "
            f"{len(high_risk)} high-risk counterparties require immediate monitoring."
        )
        return SkillResult(
            skill_name=self.name,
            output={"affected_borrowers": affected, "total_exposure_mm": round(total_exposure, 1),
                    "affected_count": len(affected), "high_risk_count": len(high_risk),
                    "cascade_depth": max_depth, "sector_heatmap": dict(heatmap)},
            explanation=explanation,
            confidence=0.82,
        )


# ══════════════════════════════════════════════════════════════════════════════
# SKILL 3: Position Sizing / Action Sizing
# Determines recommended exposure reduction amounts
# ══════════════════════════════════════════════════════════════════════════════

class ActionSizingSkill:
    """
    Sizes recommended actions (covenant waiver, exposure reduction)
    based on risk score and portfolio constraints.
    """
    name = "action_sizing_skill"

    def size_action(self, borrower_data: Dict, credit_score: float,
                    compliance_verdict: str, contagion_exposure_mm: float) -> SkillResult:
        loan_mm   = borrower_data["loan_size_mm"]
        dscr      = borrower_data["current_dscr"]
        arc       = borrower_data["stress_arc"]

        actions = []
        risk_score = 100 - credit_score  # invert: high risk = high score

        # Action 1: Covenant waiver / watchlist
        if dscr < 0.90:
            deadline_days = 7 if dscr < 0.75 else 30
            actions.append({
                "priority": "IMMEDIATE" if dscr < 0.75 else "THIS_WEEK",
                "action":   f"Schedule covenant waiver discussion — DSCR {dscr:.2f}× below threshold",
                "owner":    "Relationship Manager + Credit Officer",
                "deadline": f"{deadline_days} days",
                "rationale": f"DSCR {dscr:.2f}× is {'in breach' if dscr<0.75 else 'approaching breach'} of {0.75}× covenant",
            })

        # Action 2: Exposure reduction (if risk score high enough)
        if risk_score > 55 and loan_mm > 50:
            reduction_pct = min(30, risk_score * 0.4)
            reduction_mm  = round(loan_mm * reduction_pct / 100, 1)
            actions.append({
                "priority": "THIS_WEEK" if risk_score > 70 else "MONITOR",
                "action":   f"Target {reduction_pct:.0f}% exposure reduction (${reduction_mm}M) at next refinancing",
                "owner":    "Portfolio Management",
                "deadline": "Next revolving credit window",
                "rationale": f"Risk score {risk_score:.0f}/100 warrants position reduction",
            })

        # Action 3: Sector origination pause (if compliance flag)
        if compliance_verdict in ["WARN", "BREACH"]:
            actions.append({
                "priority": "THIS_WEEK",
                "action":   f"Pause new originations in sector until concentration < 8%",
                "owner":    "Sector Head + Chief Credit Officer",
                "deadline": "Effective immediately",
                "rationale": f"Sector concentration approaching JPMC policy limit",
            })

        # Action 4: Contagion monitoring
        if contagion_exposure_mm > 100:
            actions.append({
                "priority": "THIS_WEEK",
                "action":   f"Initiate monitoring reviews for {len([a for a in actions if 'contagion' not in a.get('action','')])+1} secondary exposures (${contagion_exposure_mm:,.0f}M)",
                "owner":    "Credit Risk Analytics",
                "deadline": "14 days",
                "rationale": "Supply chain contagion risk identified",
            })

        # Action 5: Credit committee escalation
        if loan_mm > 500 or risk_score > 75:
            actions.append({
                "priority": "THIS_WEEK",
                "action":   "Escalate to Credit Committee for formal review",
                "owner":    "Senior Credit Officer",
                "deadline": "Next Credit Committee meeting",
                "rationale": f"{'Large exposure' if loan_mm>500 else 'Elevated risk score'} triggers escalation threshold",
            })

        explanation = f"{len(actions)} actions recommended. Risk score: {risk_score:.0f}/100. Arc: {arc}."
        return SkillResult(
            skill_name=self.name,
            output={"actions": actions, "risk_score": round(risk_score, 1),
                    "action_count": len(actions)},
            explanation=explanation,
            confidence=0.88,
        )


# ══════════════════════════════════════════════════════════════════════════════
# SKILL 4: Executive Narrative Generator
# Produces human-readable credit memos and alert text
# ══════════════════════════════════════════════════════════════════════════════

class NarrativeSkill:
    """
    Generates structured human-readable narratives for credit decisions.
    Used by Orchestrator to produce the credit officer summary.
    """
    name = "narrative_skill"

    def generate_executive_summary(
        self,
        borrower_data: Dict,
        credit_score: float,
        credit_rating: str,
        contagion_count: int,
        contagion_exposure_mm: float,
        compliance_verdict: str,
        action_count: int,
        risk_verdict: str,
        scenario_impact_mm: float,
    ) -> SkillResult:
        name  = borrower_data["company_name"]
        dscr  = borrower_data["current_dscr"]
        lev   = borrower_data["current_leverage"]
        loan  = borrower_data["loan_size_mm"]
        arc   = borrower_data["stress_arc"].replace("_", " ")
        sector = borrower_data.get("sector_name", borrower_data["sector_code"])

        verdict_phrases = {
            "APPROVE": "no immediate action is required beyond enhanced monitoring",
            "WARN":    "proactive engagement with the borrower is recommended",
            "VETO":    "immediate escalation and remediation action is required",
        }

        summary = (
            f"{name} ({sector}) — Credit Review Summary\n\n"
            f"PRISM has completed a multi-agent credit review of {name}, a ${loan:,.0f}M "
            f"{sector} borrower currently in {arc} arc.\n\n"
            f"CREDIT QUALITY: The borrower has been assessed at {credit_rating} "
            f"(score: {credit_score:.0f}/100). Current DSCR of {dscr:.2f}× is "
            f"{'in breach of' if dscr<0.75 else ('approaching' if dscr<0.90 else 'above')} "
            f"the {0.75:.2f}× covenant threshold. Net leverage of {lev:.1f}× is "
            f"{'elevated' if lev>4 else 'within acceptable range'}.\n\n"
            f"CONTAGION RISK: {contagion_count} supply chain counterparties identified "
            f"with secondary exposure of ${contagion_exposure_mm:,.0f}M.\n\n"
            f"REGULATORY STATUS: {compliance_verdict} — "
            f"{'all limits within policy' if compliance_verdict=='PASS' else 'concentration limits require attention'}.\n\n"
            f"RATE SCENARIO: A 200bps rate shock would create ${scenario_impact_mm:,.0f}M "
            f"in additional stressed exposure across the sector.\n\n"
            f"RECOMMENDATION: Risk verdict is {risk_verdict} — {verdict_phrases.get(risk_verdict, '')}. "
            f"{action_count} actions have been prioritised for the credit officer."
        )

        alert_text = (
            f"PRISM ALERT [{risk_verdict}] {name} | {sector} | "
            f"DSCR: {dscr:.2f}× | Score: {credit_score:.0f}/100 | "
            f"Contagion: {contagion_count} peers | Actions: {action_count}"
        )

        return SkillResult(
            skill_name=self.name,
            output={"executive_summary": summary, "alert_text": alert_text,
                    "word_count": len(summary.split())},
            explanation="Executive summary generated for credit officer dashboard",
            confidence=0.95,
        )


# ── Skills Registry ────────────────────────────────────────────────────────────

class SkillsRegistry:
    def __init__(self):
        self.credit_scoring = CreditScoringSkill()
        self.contagion      = ContagionSkill()
        self.action_sizing  = ActionSizingSkill()
        self.narrative      = NarrativeSkill()

    def list_skills(self):
        return [self.credit_scoring.name, self.contagion.name,
                self.action_sizing.name, self.narrative.name]

skills = SkillsRegistry()
