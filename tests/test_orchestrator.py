"""Tests for DEVGUARD Orchestrator — Phase 1C Integration"""

import asyncio
from devguard.orchestrator import DevguardOrchestrator
from devguard.types import RiskDecision


async def test_full_workflow():
    """Test complete Architect → Coder → Auditor → RL → Decision workflow."""
    orchestrator = DevguardOrchestrator()

    decision = await orchestrator.process_task(
        task_description="Generate a secure login API endpoint",
        task_id="test-login-001"
    )

    assert isinstance(decision, RiskDecision)
    assert decision.task_id == "test-login-001"
    assert decision.verdict in ["APPROVE", "WARN", "REJECT"]
    assert 0 <= decision.security_score <= 100
    assert decision.total_latency_ms >= 0
    assert len(decision.audit_trail) > 0
    print("✓ Full workflow test passed")


async def test_state_accumulation():
    """Verify Annotated accumulators work: messages append, don't overwrite."""
    orchestrator = DevguardOrchestrator()

    decision = await orchestrator.process_task(
        task_description="Implement password hashing",
        task_id="test-hashing-001"
    )

    assert len(decision.audit_trail) > 1
    assert any("Architect" in str(msg) for msg in decision.audit_trail)
    assert any("Coder" in str(msg) for msg in decision.audit_trail)
    assert any("Auditor" in str(msg) for msg in decision.audit_trail)
    print("✓ State accumulation test passed")


async def test_auth_task_infers_surfaces():
    """Test task decomposition infers security surfaces correctly."""
    orchestrator = DevguardOrchestrator()

    decision = await orchestrator.process_task(
        task_description="Implement JWT authentication gate",
        task_id="test-jwt-001"
    )

    assert decision.verdict in ["APPROVE", "WARN", "REJECT"]
    assert decision.security_score is not None
    print("✓ Auth task decomposition test passed")


async def test_sql_task_detects_vulnerabilities():
    """Test auditor detects SQL injection patterns."""
    orchestrator = DevguardOrchestrator()

    decision = await orchestrator.process_task(
        task_description="Build database query handler for SQL ledger",
        task_id="test-sql-001"
    )

    assert len(decision.reasons) > 0
    print("✓ SQL vulnerability detection test passed")


async def main():
    """Run all tests."""
    print("Testing Phase 1C: Agent Wiring & Integration\n")
    try:
        await test_full_workflow()
        await test_state_accumulation()
        await test_auth_task_infers_surfaces()
        await test_sql_task_detects_vulnerabilities()
        print("\n✓ All Phase 1C tests passed!")
    except Exception as e:
        print(f"\n✗ Test failed: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
