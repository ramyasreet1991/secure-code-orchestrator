import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from shared_types import (
    AgentID, Severity, RiskVerdict, ComplianceVerdict,
    ToolCall, StressSignal,
)


def test_severity_ordering():
    assert Severity.LOW < Severity.MODERATE < Severity.HIGH < Severity.CRITICAL


def test_stress_signal_construction():
    sig = StressSignal(
        agent_id=AgentID.STRESS_SCANNER,
        borrower_id="B0001", company_name="Acme", sector_code="AUTO",
        severity=Severity.HIGH, conviction=0.7,
        dscr_current=0.8, dscr_prev=1.0, dscr_delta=-0.2,
        icr_current=2.0, leverage_current=4.5, quarters_warning=2,
        macro_sentiment=-0.3, loan_size_mm=150, supply_peer_count=3,
        reasoning="DSCR breach detected",
    )
    assert sig.borrower_id == "B0001"
    assert len(sig.signal_id) > 0


def test_tool_call_model():
    tc = ToolCall(tool_name="scan", args={"t": 3}, result_summary="5 alerts", latency_ms=42)
    assert tc.latency_ms == 42


def test_verdict_values():
    assert RiskVerdict.VETO.value == "VETO"
    assert ComplianceVerdict.BREACH.value == "BREACH"
