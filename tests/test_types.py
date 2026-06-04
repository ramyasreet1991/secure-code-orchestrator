"""
Unit Tests for DEVGUARD Type Definitions

Tests validate:
- Pydantic validation (required fields, type checking)
- Field constraints (min/max length, ranges)
- Enum validation
- JSON serialization/deserialization
"""

import pytest
from datetime import datetime
from pydantic import ValidationError

from devguard.types import (
    SecuritySurfaceArea,
    Severity,
    AuditSource,
    Subtask,
    ArchitectOutput,
    CodeGeneration,
    CoderOutput,
    AuditFinding,
    AuditorOutput,
    PromptPolicyState,
    RLRewardSignal,
    RiskDecision,
)


# ══════════════════════════════════════════════════════════════════════════════
# ENUM TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestSecuritySurfaceArea:
    def test_all_surfaces_defined(self):
        assert SecuritySurfaceArea.AUTH.value == "auth"
        assert SecuritySurfaceArea.DATA_ACCESS.value == "data_access"
        assert SecuritySurfaceArea.NETWORK_CALL.value == "network_call"
        assert SecuritySurfaceArea.CRYPTO.value == "crypto"
        assert SecuritySurfaceArea.SQL.value == "sql"
        assert SecuritySurfaceArea.FILE_IO.value == "file_io"

    def test_enum_construction(self):
        surface = SecuritySurfaceArea("auth")
        assert surface == SecuritySurfaceArea.AUTH


class TestSeverity:
    def test_all_severities_defined(self):
        assert Severity.LOW.value == "low"
        assert Severity.MEDIUM.value == "medium"
        assert Severity.HIGH.value == "high"
        assert Severity.CRITICAL.value == "critical"


class TestAuditSource:
    def test_all_sources_defined(self):
        assert AuditSource.SEMGREP.value == "semgrep"
        assert AuditSource.RAG_SIMILARITY.value == "rag_similarity"
        assert AuditSource.MANUAL.value == "manual"


# ══════════════════════════════════════════════════════════════════════════════
# ARCHITECT OUTPUT TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestSubtask:
    def test_valid_subtask(self):
        subtask = Subtask(
            description="Implement password hashing",
            security_surfaces=[SecuritySurfaceArea.AUTH, SecuritySurfaceArea.CRYPTO],
            context="User registration endpoint requires secure storage"
        )
        assert subtask.description == "Implement password hashing"
        assert len(subtask.security_surfaces) == 2
        assert subtask.id is not None  # auto-generated

    def test_subtask_missing_required_field(self):
        with pytest.raises(ValidationError) as exc:
            Subtask(security_surfaces=[SecuritySurfaceArea.AUTH])
        assert "description" in str(exc.value)

    def test_subtask_description_too_short(self):
        with pytest.raises(ValidationError):
            Subtask(
                description="Short",  # < 10 chars
                context="Context"
            )

    def test_subtask_description_too_long(self):
        with pytest.raises(ValidationError):
            Subtask(
                description="x" * 501,  # > 500 chars
                context="Context"
            )

    def test_subtask_with_dependencies(self):
        subtask = Subtask(
            description="Implement encryption",
            context="Context",
            dependencies=["sub001", "sub002"]
        )
        assert subtask.dependencies == ["sub001", "sub002"]


class TestArchitectOutput:
    def test_valid_architect_output(self):
        subtask = Subtask(
            description="Implement password hashing",
            context="User registration"
        )
        output = ArchitectOutput(
            task_id="task123",
            subtasks=[subtask],
            reasoning="Decomposed login API into security-critical subtasks",
            conviction=0.92
        )
        assert output.task_id == "task123"
        assert len(output.subtasks) == 1
        assert output.conviction == 0.92

    def test_architect_output_conviction_bounds(self):
        subtask = Subtask(description="x" * 10, context="y" * 10)

        # Conviction > 1.0 should fail
        with pytest.raises(ValidationError):
            ArchitectOutput(
                subtasks=[subtask],
                reasoning="x" * 20,
                conviction=1.5
            )

        # Conviction < 0.0 should fail
        with pytest.raises(ValidationError):
            ArchitectOutput(
                subtasks=[subtask],
                reasoning="x" * 20,
                conviction=-0.1
            )

        # Conviction in [0, 1] should pass
        output = ArchitectOutput(
            subtasks=[subtask],
            reasoning="x" * 20,
            conviction=0.0
        )
        assert output.conviction == 0.0

    def test_architect_output_min_subtasks(self):
        with pytest.raises(ValidationError):
            ArchitectOutput(
                subtasks=[],  # min_items=1
                reasoning="x" * 20
            )

    def test_architect_output_max_subtasks(self):
        subtasks = [
            Subtask(description=f"Sub {i}", context=f"Context {i}")
            for i in range(11)  # max_items=10
        ]
        with pytest.raises(ValidationError):
            ArchitectOutput(
                subtasks=subtasks,
                reasoning="x" * 20
            )


# ══════════════════════════════════════════════════════════════════════════════
# CODER OUTPUT TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestCodeGeneration:
    def test_valid_code_generation(self):
        code = CodeGeneration(
            subtask_id="sub001",
            code="import bcrypt\nprint('hello')",
            language="python",
            model_used="claude-sonnet-4-20250514",
            latency_ms=1250
        )
        assert code.subtask_id == "sub001"
        assert "bcrypt" in code.code
        assert code.latency_ms == 1250

    def test_code_generation_empty_code(self):
        with pytest.raises(ValidationError):
            CodeGeneration(
                subtask_id="sub001",
                code="",  # min_length=1
            )

    def test_code_generation_negative_latency(self):
        with pytest.raises(ValidationError):
            CodeGeneration(
                subtask_id="sub001",
                code="x" * 10,
                latency_ms=-100
            )


class TestCoderOutput:
    def test_valid_coder_output(self):
        code_block = CodeGeneration(subtask_id="sub001", code="print('x')")
        output = CoderOutput(
            code_blocks=[code_block],
            security_rationale="Used safe practices",
            conviction=0.88
        )
        assert len(output.code_blocks) == 1
        assert output.conviction == 0.88

    def test_coder_output_empty_code_blocks(self):
        with pytest.raises(ValidationError):
            CoderOutput(
                code_blocks=[],  # min_items=1
                security_rationale="x" * 10
            )

    def test_coder_output_conviction_bounds(self):
        code_block = CodeGeneration(subtask_id="sub001", code="x" * 10)

        with pytest.raises(ValidationError):
            CoderOutput(
                code_blocks=[code_block],
                security_rationale="x" * 10,
                conviction=1.5
            )


# ══════════════════════════════════════════════════════════════════════════════
# AUDITOR OUTPUT TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestAuditFinding:
    def test_valid_audit_finding(self):
        finding = AuditFinding(
            code_location="line 42",
            finding="SQL injection vulnerability",
            cve_references=["CVE-2019-9193"],
            severity=Severity.CRITICAL,
            source=AuditSource.SEMGREP,
            remediation="Use parameterized queries",
            confidence=1.0
        )
        assert finding.severity == Severity.CRITICAL
        assert finding.source == AuditSource.SEMGREP
        assert finding.confidence == 1.0

    def test_audit_finding_missing_required(self):
        with pytest.raises(ValidationError) as exc:
            AuditFinding(
                code_location="line 42",
                severity=Severity.HIGH,
                source=AuditSource.SEMGREP,
                remediation="Fix it"
            )
        assert "finding" in str(exc.value)

    def test_audit_finding_confidence_bounds(self):
        with pytest.raises(ValidationError):
            AuditFinding(
                code_location="line 42",
                finding="x" * 5,
                severity=Severity.HIGH,
                source=AuditSource.SEMGREP,
                remediation="x" * 5,
                confidence=1.5
            )

    def test_audit_finding_finding_too_short(self):
        with pytest.raises(ValidationError):
            AuditFinding(
                code_location="line 42",
                finding="Bad",  # < 5 chars
                severity=Severity.HIGH,
                source=AuditSource.SEMGREP,
                remediation="x" * 5
            )


class TestAuditorOutput:
    def test_valid_auditor_output_no_findings(self):
        output = AuditorOutput(
            findings=[],
            remediation_suggestions=[],
            vulnerability_count_by_severity={},
            conviction=0.92
        )
        assert len(output.findings) == 0
        assert output.conviction == 0.92

    def test_valid_auditor_output_with_findings(self):
        finding = AuditFinding(
            code_location="line 42",
            finding="SQL injection",
            severity=Severity.CRITICAL,
            source=AuditSource.SEMGREP,
            remediation="Use parameterized queries"
        )
        output = AuditorOutput(
            findings=[finding],
            remediation_suggestions=["Use parameterized queries"],
            vulnerability_count_by_severity={"CRITICAL": 1, "HIGH": 0},
            conviction=0.92
        )
        assert len(output.findings) == 1
        assert output.vulnerability_count_by_severity["CRITICAL"] == 1


# ══════════════════════════════════════════════════════════════════════════════
# RL FEEDBACK LOOP TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestPromptPolicyState:
    def test_valid_policy_state(self):
        policy = PromptPolicyState(
            policy_version="v5",
            learned_tokens={"auth": 0.2, "sql": 0.3, "xss": 0.5},
            update_count=5,
            vuln_improvement_pct=18.5
        )
        assert policy.policy_version == "v5"
        assert policy.update_count == 5
        assert sum(policy.learned_tokens.values()) == 1.0

    def test_policy_state_default_values(self):
        policy = PromptPolicyState()
        assert policy.policy_version == "v0"
        assert policy.update_count == 0
        assert policy.learned_tokens == {}

    def test_policy_state_vuln_improvement_bounds(self):
        with pytest.raises(ValidationError):
            PromptPolicyState(vuln_improvement_pct=101.0)

        with pytest.raises(ValidationError):
            PromptPolicyState(vuln_improvement_pct=-1.0)

    def test_policy_state_negative_update_count(self):
        with pytest.raises(ValidationError):
            PromptPolicyState(update_count=-1)


class TestRLRewardSignal:
    def test_valid_reward_signal(self):
        reward = RLRewardSignal(
            vuln_reduction=0.8,
            code_quality=0.75,
            security_debt_added=0.1,
            total_reward=0.68,
            policy_version="v4"
        )
        assert reward.vuln_reduction == 0.8
        assert reward.total_reward == 0.68
        assert reward.policy_version == "v4"

    def test_reward_signal_component_bounds(self):
        with pytest.raises(ValidationError):
            RLRewardSignal(vuln_reduction=1.5)  # > 1.0

        with pytest.raises(ValidationError):
            RLRewardSignal(code_quality=-0.1)  # < 0.0

    def test_reward_signal_timestamp_auto_set(self):
        reward = RLRewardSignal()
        assert reward.timestamp is not None
        assert isinstance(reward.timestamp, datetime)


# ══════════════════════════════════════════════════════════════════════════════
# FINAL DECISION TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestRiskDecision:
    def test_valid_risk_decision(self):
        decision = RiskDecision(
            task_id="task123",
            verdict="WARN",
            security_score=62.5,
            reasons=["SQL injection risk"],
            recommended_fixes=["Use parameterized queries"],
            total_latency_ms=3500
        )
        assert decision.task_id == "task123"
        assert decision.verdict == "WARN"
        assert decision.security_score == 62.5
        assert decision.decision_id is not None

    def test_risk_decision_security_score_bounds(self):
        with pytest.raises(ValidationError):
            RiskDecision(
                task_id="task123",
                verdict="WARN",
                security_score=101.0  # > 100.0
            )

        with pytest.raises(ValidationError):
            RiskDecision(
                task_id="task123",
                verdict="WARN",
                security_score=-1.0  # < 0.0
            )

    def test_risk_decision_verdict_values(self):
        for verdict in ["APPROVE", "WARN", "REJECT"]:
            decision = RiskDecision(
                task_id="task123",
                verdict=verdict,
                security_score=50.0
            )
            assert decision.verdict == verdict

    def test_risk_decision_auto_id_generation(self):
        decision1 = RiskDecision(task_id="t1", verdict="APPROVE", security_score=90)
        decision2 = RiskDecision(task_id="t2", verdict="WARN", security_score=50)
        assert decision1.decision_id != decision2.decision_id


# ══════════════════════════════════════════════════════════════════════════════
# JSON SERIALIZATION TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestSerialization:
    def test_subtask_json_roundtrip(self):
        subtask = Subtask(
            description="Implement hashing",
            security_surfaces=[SecuritySurfaceArea.AUTH],
            context="Context"
        )
        json_data = subtask.model_dump_json()
        reconstructed = Subtask.model_validate_json(json_data)
        assert reconstructed.description == subtask.description
        assert reconstructed.security_surfaces == subtask.security_surfaces

    def test_architect_output_json_roundtrip(self):
        subtask = Subtask(description="x" * 10, context="y" * 10)
        output = ArchitectOutput(
            task_id="task123",
            subtasks=[subtask],
            reasoning="z" * 20
        )
        json_data = output.model_dump_json()
        reconstructed = ArchitectOutput.model_validate_json(json_data)
        assert reconstructed.task_id == output.task_id
        assert len(reconstructed.subtasks) == 1

    def test_risk_decision_json_roundtrip(self):
        decision = RiskDecision(
            task_id="task123",
            verdict="WARN",
            security_score=65.0,
            reasons=["Risk A", "Risk B"],
            recommended_fixes=["Fix A"]
        )
        json_data = decision.model_dump_json()
        reconstructed = RiskDecision.model_validate_json(json_data)
        assert reconstructed.task_id == decision.task_id
        assert reconstructed.verdict == decision.verdict
        assert len(reconstructed.reasons) == 2


# ══════════════════════════════════════════════════════════════════════════════
# INTEGRATION TESTS
# ══════════════════════════════════════════════════════════════════════════════

class TestFullWorkflow:
    def test_end_to_end_workflow(self):
        """Test complete workflow: Architect → Coder → Auditor → Decision"""

        # Architect decomposes task
        subtask = Subtask(
            description="Implement secure login",
            security_surfaces=[SecuritySurfaceArea.AUTH, SecuritySurfaceArea.CRYPTO],
            context="User registration endpoint"
        )
        architect_out = ArchitectOutput(
            task_id="task001",
            subtasks=[subtask],
            reasoning="Decomposed into security-critical components",
            conviction=0.92
        )

        # Coder generates code
        code = CodeGeneration(
            subtask_id=subtask.id,
            code="import bcrypt\nprint('secure')",
            language="python"
        )
        coder_out = CoderOutput(
            code_blocks=[code],
            security_rationale="Used bcrypt for hashing",
            conviction=0.88
        )

        # Auditor finds issues
        finding = AuditFinding(
            code_location="line 2",
            finding="Missing input validation",
            severity=Severity.MEDIUM,
            source=AuditSource.SEMGREP,
            remediation="Add input validation"
        )
        auditor_out = AuditorOutput(
            findings=[finding],
            vulnerability_count_by_severity={"MEDIUM": 1},
            conviction=0.90
        )

        # RL loop computes reward
        reward = RLRewardSignal(
            vuln_reduction=0.8,
            code_quality=0.75,
            security_debt_added=0.1,
            total_reward=0.68,
            policy_version="v0"
        )

        # Final decision
        decision = RiskDecision(
            task_id=architect_out.task_id,
            verdict="WARN",
            security_score=72.0,
            reasons=["Missing input validation"],
            recommended_fixes=["Add input validation"],
            audit_trail=[
                {"step": "architect", "conviction": architect_out.conviction},
                {"step": "coder", "conviction": coder_out.conviction},
                {"step": "auditor", "conviction": auditor_out.conviction},
            ],
            total_latency_ms=3500
        )

        # Verify complete workflow
        assert decision.task_id == architect_out.task_id
        assert decision.verdict == "WARN"
        assert len(decision.audit_trail) == 3
        assert decision.security_score == 72.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
