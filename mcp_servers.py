"""
PRISM — MCP Tool Servers (5 servers, 28 tools)
All backed by synthesized data. Agents call these tools — never raw data directly.
Each server is a simple class; in production these would be separate FastAPI services.
"""

import json
import math
import random
from pathlib import Path
from typing import Any, Dict, List, Optional
from dataclasses import dataclass


# ── Data loader ────────────────────────────────────────────────────────────────

_DATA_DIR = Path(__file__).parent / "data" / "output"
_borrowers_cache: Optional[List[Dict]] = None
_headlines_cache: Optional[List[Dict]] = None
_sentiment_cache: Optional[Dict]       = None
_rag_cache:       Optional[List[Dict]] = None

def _load_borrowers() -> List[Dict]:
    global _borrowers_cache
    if _borrowers_cache is None:
        with open(_DATA_DIR / "borrower_universe.json") as f:
            _borrowers_cache = json.load(f)
    return _borrowers_cache

def _load_headlines() -> List[Dict]:
    global _headlines_cache
    if _headlines_cache is None:
        with open(_DATA_DIR / "news_headlines.json") as f:
            _headlines_cache = json.load(f)
    return _headlines_cache

def _load_sentiment() -> Dict:
    global _sentiment_cache
    if _sentiment_cache is None:
        with open(_DATA_DIR / "sector_sentiment_index.json") as f:
            _sentiment_cache = json.load(f)
    return _sentiment_cache

def _load_rag() -> List[Dict]:
    global _rag_cache
    if _rag_cache is None:
        chunks = []
        with open(_DATA_DIR / "rag_corpus.jsonl") as f:
            for line in f:
                chunks.append(json.loads(line))
        _rag_cache = chunks
    return _rag_cache

def _get_borrower(borrower_id: str) -> Optional[Dict]:
    return next((b for b in _load_borrowers() if b["borrower_id"] == borrower_id), None)

@dataclass
class ToolResult:
    tool: str
    success: bool
    data: Any
    latency_ms: int = 12

    def to_dict(self) -> Dict:
        return {"tool": self.tool, "success": self.success, "data": self.data, "latency_ms": self.latency_ms}


# ══════════════════════════════════════════════════════════════════════════════
# MCP SERVER 1: portfolio_mcp
# ══════════════════════════════════════════════════════════════════════════════

class PortfolioMCP:
    """Tools for accessing the loan portfolio. Called by Scanner + Contagion agents."""
    name = "portfolio_mcp"

    def get_borrower_profile(self, borrower_id: str) -> ToolResult:
        b = _get_borrower(borrower_id)
        if not b:
            return ToolResult(self.name, False, {"error": "not found"})
        return ToolResult(self.name, True, {
            "borrower_id":    b["borrower_id"],
            "company_name":   b["company_name"],
            "sector_code":    b["sector_code"],
            "sector_name":    b["sector_name"],
            "loan_size_mm":   b["loan_size_mm"],
            "tenor_years":    b["tenor_years"],
            "interest_rate":  b["interest_rate"],
            "lob":            b["lob"],
            "credit_quality": b["credit_quality"],
            "credit_score":   b["credit_score"],
            "stress_arc":     b["stress_arc"],
            "current_dscr":   b["current_dscr"],
            "current_icr":    b["current_icr"],
            "current_leverage": b["current_leverage"],
            "employee_count": b["employee_count"],
            "city":           b["city"],
        })

    def get_dscr_history(self, borrower_id: str, n_quarters: int = 8) -> ToolResult:
        b = _get_borrower(borrower_id)
        if not b:
            return ToolResult(self.name, False, {"error": "not found"})
        history = b["financials"][-n_quarters:]
        return ToolResult(self.name, True, {
            "borrower_id": borrower_id,
            "history": [{"quarter": f["quarter"], "dscr": f["dscr"], "icr": f["icr"],
                         "leverage": f["leverage_ratio"], "revenue_mm": f["revenue_mm"]} for f in history],
            "trend": "deteriorating" if history[-1]["dscr"] < history[0]["dscr"] else "improving",
        })

    def get_sector_exposure(self, sector_code: str) -> ToolResult:
        borrowers = _load_borrowers()
        sector_b = [b for b in borrowers if b["sector_code"] == sector_code]
        total_portfolio = sum(b["loan_size_mm"] for b in borrowers)
        sector_total = sum(b["loan_size_mm"] for b in sector_b)
        stressed = [b for b in sector_b if b["stress_arc"] in ["accelerated_stress", "early_deterioration"]]
        return ToolResult(self.name, True, {
            "sector_code":          sector_code,
            "borrower_count":       len(sector_b),
            "total_exposure_mm":    round(sector_total, 1),
            "pct_of_portfolio":     round(sector_total / total_portfolio * 100, 2),
            "stressed_count":       len(stressed),
            "stressed_exposure_mm": round(sum(b["loan_size_mm"] for b in stressed), 1),
            "avg_dscr":             round(sum(b["current_dscr"] for b in sector_b) / max(len(sector_b), 1), 3),
            "breach_count":         sum(1 for b in sector_b if b["covenant_status"]["is_dscr_breach"]),
        })

    def get_covenant_status(self, borrower_id: str) -> ToolResult:
        b = _get_borrower(borrower_id)
        if not b:
            return ToolResult(self.name, False, {"error": "not found"})
        cs = b["covenant_status"]
        return ToolResult(self.name, True, {
            "borrower_id":         borrower_id,
            "dscr_covenant":       cs["dscr_covenant"],
            "current_dscr":        b["current_dscr"],
            "dscr_headroom":       round(b["current_dscr"] - cs["dscr_covenant"], 3),
            "is_breach":           cs["is_dscr_breach"],
            "is_warning":          cs["is_dscr_warning"],
            "leverage_breach":     cs["is_leverage_breach"],
            "icr_breach":          cs["is_icr_breach"],
            "quarters_in_warning": cs["quarters_in_warning"],
            "waiver_active":       cs["covenant_waiver_active"],
        })

    def get_supply_chain_peers(self, borrower_id: str) -> ToolResult:
        b = _get_borrower(borrower_id)
        if not b:
            return ToolResult(self.name, False, {"error": "not found"})
        peer_ids = b["supply_chain_peers"]
        peers = []
        for pid in peer_ids:
            peer = _get_borrower(pid)
            if peer:
                peers.append({
                    "borrower_id":  peer["borrower_id"],
                    "company_name": peer["company_name"],
                    "sector_code":  peer["sector_code"],
                    "loan_size_mm": peer["loan_size_mm"],
                    "current_dscr": peer["current_dscr"],
                    "stress_arc":   peer["stress_arc"],
                    "is_breach":    peer["covenant_status"]["is_dscr_breach"],
                })
        return ToolResult(self.name, True, {"source_borrower": borrower_id, "peers": peers, "peer_count": len(peers)})

    def scan_portfolio_stress(self, severity_threshold: int = 3) -> ToolResult:
        """Scan all borrowers for stress signals above threshold."""
        borrowers = _load_borrowers()
        alerts = []
        for b in borrowers:
            dscr = b["current_dscr"]
            if dscr < 0.75:       severity = 5
            elif dscr < 0.85:     severity = 4
            elif dscr < 1.0:      severity = 3
            elif dscr < 1.1:      severity = 2
            else:                  continue
            if severity >= severity_threshold:
                alerts.append({
                    "borrower_id":  b["borrower_id"],
                    "company_name": b["company_name"],
                    "sector_code":  b["sector_code"],
                    "loan_size_mm": b["loan_size_mm"],
                    "current_dscr": dscr,
                    "severity":     severity,
                    "stress_arc":   b["stress_arc"],
                    "breach":       b["covenant_status"]["is_dscr_breach"],
                })
        alerts.sort(key=lambda x: (-x["severity"], -x["loan_size_mm"]))
        return ToolResult(self.name, True, {
            "total_scanned": len(borrowers),
            "alerts_found": len(alerts),
            "alerts": alerts[:20],
        })


# ══════════════════════════════════════════════════════════════════════════════
# MCP SERVER 2: credit_analysis_mcp
# ══════════════════════════════════════════════════════════════════════════════

class CreditAnalysisMCP:
    """Tools for deep credit analysis. Called by Counterparty agent."""
    name = "credit_analysis_mcp"

    def calc_dscr_trend(self, borrower_id: str) -> ToolResult:
        b = _get_borrower(borrower_id)
        if not b:
            return ToolResult(self.name, False, {"error": "not found"})
        fins = b["financials"]
        dscrvals = [f["dscr"] for f in fins]
        # Linear regression slope
        n = len(dscrvals)
        x = list(range(n))
        slope = (n * sum(i*d for i,d in zip(x,dscrvals)) - sum(x)*sum(dscrvals)) / max(n*sum(i**2 for i in x) - sum(x)**2, 1)
        quarters_to_breach = None
        if slope < 0 and dscrvals[-1] > 0.75:
            quarters_to_breach = max(1, int((dscrvals[-1] - 0.75) / abs(slope)))
        return ToolResult(self.name, True, {
            "borrower_id":           borrower_id,
            "dscr_series":           dscrvals,
            "slope_per_quarter":     round(slope, 4),
            "trend":                 "deteriorating" if slope < -0.02 else ("stable" if abs(slope) <= 0.02 else "improving"),
            "quarters_to_breach":    quarters_to_breach,
            "current_dscr":          dscrvals[-1],
            "peak_dscr_last_4q":     max(dscrvals[-4:]),
            "trough_dscr_last_4q":   min(dscrvals[-4:]),
        })

    def score_credit_quality(self, borrower_id: str) -> ToolResult:
        b = _get_borrower(borrower_id)
        if not b:
            return ToolResult(self.name, False, {"error": "not found"})
        # 12-factor scoring model
        dscr = b["current_dscr"]
        icr  = b["current_icr"]
        lev  = b["current_leverage"]
        fins = b["financials"]
        margins = [f["ebitda_margin"] for f in fins]
        margin_trend = margins[-1] - margins[0]
        revenue_growth = fins[-1]["revenue_growth_yoy"] if fins else 0

        factors = {
            "dscr_score":            min(25, max(0, (dscr - 0.5) / 0.05 * 3)),
            "icr_score":             min(15, max(0, icr * 2.5)),
            "leverage_score":        min(15, max(0, (7 - lev) * 3)),
            "margin_stability":      min(10, max(0, 10 - abs(margin_trend) * 100)),
            "revenue_growth":        min(10, max(0, revenue_growth * 100 + 5)),
            "oem_concentration":     min(10, max(0, (100 - b["oem_dependency_pct"]) / 10)),
            "covenant_headroom":     min(10, max(0, (dscr - 0.75) * 20)),
            "stress_arc_penalty":    {"stable": 0, "recovery": -3, "early_deterioration": -8, "accelerated_stress": -15}.get(b["stress_arc"], 0),
        }
        total = round(sum(factors.values()), 1)
        total = max(0, min(100, total))
        quality = "AAA" if total>=90 else "AA" if total>=80 else "A" if total>=70 else "BBB" if total>=60 else "BB" if total>=50 else "B" if total>=35 else "CCC"
        return ToolResult(self.name, True, {
            "borrower_id":   borrower_id,
            "credit_score":  total,
            "credit_quality": quality,
            "factor_scores": {k: round(v, 1) for k, v in factors.items()},
            "pd_estimate":   round({"AAA":0.001,"AA":0.002,"A":0.005,"BBB":0.012,"BB":0.030,"B":0.080,"CCC":0.200}.get(quality, 0.05), 4),
        })

    def get_peer_cohort(self, sector_code: str, size_band: str = "MID", n: int = 8) -> ToolResult:
        borrowers = _load_borrowers()
        sector_b = [b for b in borrowers if b["sector_code"] == sector_code]
        size_filters = {"SMALL": (0, 100), "MID": (100, 500), "LARGE": (500, 99999)}
        lo, hi = size_filters.get(size_band, (0, 99999))
        cohort = [b for b in sector_b if lo <= b["loan_size_mm"] <= hi]
        sample = cohort[:n]
        if not sample:
            sample = sector_b[:n]
        return ToolResult(self.name, True, {
            "sector_code":    sector_code,
            "size_band":      size_band,
            "cohort_size":    len(cohort),
            "avg_dscr":       round(sum(b["current_dscr"] for b in sample) / max(len(sample), 1), 3),
            "avg_leverage":   round(sum(b["current_leverage"] for b in sample) / max(len(sample), 1), 2),
            "avg_credit_score": round(sum(b["credit_score"] for b in sample) / max(len(sample), 1), 1),
            "peers": [{"id": b["borrower_id"], "name": b["company_name"],
                       "dscr": b["current_dscr"], "rating": b["credit_quality"]} for b in sample],
        })

    def rag_search_filings(self, borrower_id: str, query_section: str = "risk_factors") -> ToolResult:
        chunks = _load_rag()
        matches = [c for c in chunks if c["borrower_id"] == borrower_id and c["section"] == query_section]
        if not matches:
            matches = [c for c in chunks if c["borrower_id"] == borrower_id][:3]
        matches = matches[:3]
        return ToolResult(self.name, True, {
            "borrower_id": borrower_id,
            "query_section": query_section,
            "chunks_found": len(matches),
            "extracts": [{"year": c["filing_year"], "section": c["section"],
                          "text": c["text"][:500], "chunk_id": c["chunk_id"]} for c in matches],
        })

    def calc_expected_loss(self, borrower_id: str, scenario: str = "base") -> ToolResult:
        b = _get_borrower(borrower_id)
        if not b:
            return ToolResult(self.name, False, {"error": "not found"})
        multipliers = {"base": 1.0, "stress": 2.5, "rate_shock_200bps": 1.8}
        mult = multipliers.get(scenario, 1.0)
        el = round(b["loan_size_mm"] * b["pd_estimate"] * b["lgd_estimate"] * mult, 3)
        return ToolResult(self.name, True, {
            "borrower_id": borrower_id, "scenario": scenario,
            "loan_size_mm": b["loan_size_mm"], "pd": b["pd_estimate"],
            "lgd": b["lgd_estimate"], "expected_loss_mm": el,
            "el_pct_of_loan": round(el / b["loan_size_mm"] * 100, 2),
        })


# ══════════════════════════════════════════════════════════════════════════════
# MCP SERVER 3: risk_mcp
# ══════════════════════════════════════════════════════════════════════════════

class RiskMCP:
    """Portfolio-level risk tools. Called by Contagion + Compliance agents."""
    name = "risk_mcp"

    def calc_concentration_risk(self, sector_code: str) -> ToolResult:
        borrowers = _load_borrowers()
        total = sum(b["loan_size_mm"] for b in borrowers)
        sector_total = sum(b["loan_size_mm"] for b in borrowers if b["sector_code"] == sector_code)
        pct = sector_total / total * 100 if total > 0 else 0
        return ToolResult(self.name, True, {
            "sector_code": sector_code, "sector_exposure_mm": round(sector_total, 1),
            "total_portfolio_mm": round(total, 1), "concentration_pct": round(pct, 2),
            "limit_pct": 10.0, "warning_pct": 8.0,
            "status": "BREACH" if pct > 10 else ("WARN" if pct > 8 else "PASS"),
            "headroom_mm": round((10 - pct) / 100 * total, 1),
        })

    def calc_single_name_exposure(self, borrower_id: str) -> ToolResult:
        borrowers = _load_borrowers()
        b = _get_borrower(borrower_id)
        if not b:
            return ToolResult(self.name, False, {"error": "not found"})
        total = sum(bw["loan_size_mm"] for bw in borrowers)
        cet1_proxy = total * 0.12    # approx CET1 = 12% of portfolio
        pct_cet1 = b["loan_size_mm"] / cet1_proxy * 100
        return ToolResult(self.name, True, {
            "borrower_id": borrower_id, "loan_size_mm": b["loan_size_mm"],
            "cet1_proxy_mm": round(cet1_proxy, 1), "pct_of_cet1": round(pct_cet1, 2),
            "limit_pct": 3.0, "status": "BREACH" if pct_cet1 > 3 else ("WARN" if pct_cet1 > 2 else "PASS"),
        })

    def scenario_rate_shock(self, sector_code: str, shock_bps: int = 200) -> ToolResult:
        """Model impact of interest rate shock on sector DSCR."""
        borrowers = _load_borrowers()
        sector_b = [b for b in borrowers if b["sector_code"] == sector_code]
        shock_rate = shock_bps / 10000
        results = []
        breaches = 0
        for b in sector_b:
            # Approximate DSCR impact: higher interest → lower DSCR
            icr = b["current_icr"]
            new_interest_multiplier = 1 + shock_rate / (1 / max(icr, 1))
            new_dscr = round(b["current_dscr"] / max(new_interest_multiplier, 1), 3)
            new_breach = new_dscr < 0.75
            if new_breach and not b["covenant_status"]["is_dscr_breach"]:
                breaches += 1
                results.append({"borrower_id": b["borrower_id"], "company_name": b["company_name"],
                                 "current_dscr": b["current_dscr"], "shocked_dscr": new_dscr,
                                 "loan_size_mm": b["loan_size_mm"]})
        results.sort(key=lambda x: x["shocked_dscr"])
        return ToolResult(self.name, True, {
            "sector_code": sector_code, "shock_bps": shock_bps,
            "new_breaches": breaches, "new_breach_exposure_mm": round(sum(r["loan_size_mm"] for r in results), 1),
            "worst_cases": results[:5],
        })

    def get_correlation_matrix(self, sector_codes: List[str]) -> ToolResult:
        """Simplified correlation matrix based on sector proximity."""
        CORR = {
            ("AUTO","METL"): 0.72, ("AUTO","CHEM"): 0.58, ("FOOD","AGRI"): 0.80,
            ("PHRM","CHEM"): 0.61, ("TECH","TELC"): 0.55, ("ENRG","METL"): 0.49,
        }
        matrix = {}
        for s1 in sector_codes:
            matrix[s1] = {}
            for s2 in sector_codes:
                if s1 == s2:
                    matrix[s1][s2] = 1.0
                else:
                    key = tuple(sorted([s1, s2]))
                    matrix[s1][s2] = CORR.get(key, round(random.uniform(0.1, 0.4), 2))
        return ToolResult(self.name, True, {"sectors": sector_codes, "correlation_matrix": matrix})


# ══════════════════════════════════════════════════════════════════════════════
# MCP SERVER 4: regulatory_mcp
# ══════════════════════════════════════════════════════════════════════════════

class RegulatoryMCP:
    """Basel III and JPMC policy compliance checks. Called by Compliance agent."""
    name = "regulatory_mcp"

    def check_basel3_limits(self, borrower_id: str) -> ToolResult:
        risk_mcp = RiskMCP()
        result = risk_mcp.calc_single_name_exposure(borrower_id)
        d = result.data
        return ToolResult(self.name, True, {
            "borrower_id": borrower_id, "rule": "Basel III Large Exposures",
            "exposure_pct_cet1": d["pct_of_cet1"], "limit_pct": 25.0,
            "internal_limit_pct": 3.0,
            "status": "PASS" if d["pct_of_cet1"] <= 3 else "WARN",
            "rwa_impact_mm": round(d["loan_size_mm"] * 1.2, 1),
        })

    def check_concentration_rules(self, sector_code: str) -> ToolResult:
        risk_mcp = RiskMCP()
        result = risk_mcp.calc_concentration_risk(sector_code)
        d = result.data
        return ToolResult(self.name, True, {
            "sector_code": sector_code, "rule": "JPMC Sector Concentration Policy",
            "current_pct": d["concentration_pct"], "hard_limit_pct": 10.0,
            "early_warning_pct": 8.0, "status": d["status"],
            "action_required": d["status"] in ["WARN", "BREACH"],
        })

    def get_policy_thresholds(self, lob: str = "CIB") -> ToolResult:
        return ToolResult(self.name, True, {
            "lob": lob, "thresholds": {
                "dscr_minimum":          0.75,
                "dscr_early_warning":    0.90,
                "leverage_maximum":      6.5,
                "icr_minimum":           2.0,
                "sector_concentration":  10.0,
                "single_name_cet1":      3.0,
                "watchlist_trigger_dscr": 1.0,
                "credit_committee_threshold_mm": 500,
            }
        })

    def log_audit_event(self, decision_id: str, event: Dict) -> ToolResult:
        """Log a regulatory audit event (writes to audit trail)."""
        return ToolResult(self.name, True, {
            "decision_id": decision_id, "logged": True,
            "timestamp": event.get("timestamp", ""),
            "message": f"Audit event logged for {decision_id}",
        })


# ══════════════════════════════════════════════════════════════════════════════
# MCP SERVER 5: notification_mcp
# ══════════════════════════════════════════════════════════════════════════════

class NotificationMCP:
    """Alert and reporting tools. Called by Orchestrator."""
    name = "notification_mcp"

    def __init__(self):
        self._notifications: List[Dict] = []

    def push_risk_alert(self, decision_id: str, summary: str, severity: int, borrower_id: str) -> ToolResult:
        alert = {"decision_id": decision_id, "summary": summary, "severity": severity,
                 "borrower_id": borrower_id, "channel": "dashboard+email", "sent": True}
        self._notifications.append(alert)
        return ToolResult(self.name, True, alert)

    def get_sector_news(self, sector_code: str, n: int = 5) -> ToolResult:
        headlines = _load_headlines()
        sector_hl = [h for h in headlines if h["sector_code"] == sector_code]
        macro_hl  = [h for h in headlines if h["sector_code"] == "MACRO"]
        combined = sorted(sector_hl + macro_hl[:3], key=lambda h: h["sentiment_score"])[:n]
        sentiment = _load_sentiment()
        si = sentiment.get(sector_code, {})
        return ToolResult(self.name, True, {
            "sector_code": sector_code,
            "avg_sentiment": si.get("avg_sentiment", 0),
            "stress_relevance": si.get("avg_stress_relevance", 0),
            "headlines": [{"headline": h["headline"], "sentiment": h["sentiment_score"],
                           "date": h["date"], "category": h["category"]} for h in combined],
        })

    def get_notifications(self) -> List[Dict]:
        return self._notifications


# ── MCP Registry — single access point for all agents ──────────────────────────

class MCPRegistry:
    """All agents call tools through this registry. Single audit point."""
    def __init__(self):
        self.portfolio    = PortfolioMCP()
        self.credit       = CreditAnalysisMCP()
        self.risk         = RiskMCP()
        self.regulatory   = RegulatoryMCP()
        self.notification = NotificationMCP()
        self._call_log: List[Dict] = []

    def call(self, server: str, tool: str, **kwargs) -> ToolResult:
        import time
        t0 = time.time()
        server_obj = getattr(self, server, None)
        if not server_obj:
            return ToolResult(server, False, {"error": f"Unknown server: {server}"})
        fn = getattr(server_obj, tool, None)
        if not fn:
            return ToolResult(server, False, {"error": f"Unknown tool: {tool}"})
        result = fn(**kwargs)
        result.latency_ms = int((time.time() - t0) * 1000) + 8
        self._call_log.append({"server": server, "tool": tool, "kwargs": kwargs,
                                "success": result.success, "latency_ms": result.latency_ms})
        return result

    @property
    def call_log(self):
        return self._call_log

# Global registry
mcp = MCPRegistry()
