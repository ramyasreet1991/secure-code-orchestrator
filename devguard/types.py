"""
DEVGUARD Type Definitions — All Pydantic Models

Type-safe contracts for all agent I/O, enforced by Pydantic validation.
No field is optional unless explicitly marked; use Field() for constraints.
"""

from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional
from enum import Enum
from datetime import datetime
import uuid


# ══════════════════════════════════════════════════════════════════════════════
# ENUMS
# ══════════════════════════════════════════════════════════════════════════════

class SecuritySurfaceArea(str, Enum):
    """Security-critical code patterns that need special attention."""
    AUTH = "auth"                  # Authentication, authorization, session management
    DATA_ACCESS = "data_access"    # Database queries, ORM, data layer
    NETWORK_CALL = "network_call"  # HTTP clients, API calls, external integration
    CRYPTO = "crypto"              # Encryption, hashing, key management
    SQL = "sql"                    # SQL generation, parameterization, injection risk
    FILE_IO = "file_io"            # File operations, path traversal, permissions


class Severity(str, Enum):
    """Vulnerability severity levels."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class AuditSource(str, Enum):
    """Where the finding came from."""
    SEMGREP = "semgrep"            # SAST tool (static analysis)
    RAG_SIMILARITY = "rag_similarity"  # RAG corpus match (CVE database)
    MANUAL = "manual"              # Human reviewer


# ══════════════════════════════════════════════════════════════════════════════
# ARCHITECT OUTPUT (Task Decomposition)
# ══════════════════════════════════════════════════════════════════════════════

class Subtask(BaseModel):
    """One subtask in the security-aware decomposition."""
    id: str = Field(default_factory=lambda: str(uuid.uuid4())[:8])
    description: str = Field(..., min_length=10, max_length=500)
    security_surfaces: List[SecuritySurfaceArea] = Field(default_factory=list)
    context: str = Field(..., min_length=1, max_length=2000)
    dependencies: List[str] = Field(default_factory=list)

    class Config:
        json_schema_extra = {
            "example": {
                "id": "sub001",
                "description": "Implement password hashing using bcrypt",
                "security_surfaces": ["AUTH", "CRYPTO"],
                "context": "User registration endpoint requires secure password storage",
                "dependencies": []
            }
        }


class ArchitectOutput(BaseModel):
    """Output from Architect agent — task decomposition."""
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4())[:12])
    subtasks: List[Subtask] = Field(..., min_items=1, max_items=10)
    reasoning: str = Field(..., min_length=20, max_length=2000)
    conviction: float = Field(default=0.85, ge=0.0, le=1.0)

    class Config:
        json_schema_extra = {
            "example": {
                "task_id": "task123",
                "subtasks": [{"id": "sub001", "description": "...", "security_surfaces": ["AUTH"], "context": "...", "dependencies": []}],
                "reasoning": "Decomposed login API into 3 security-critical subtasks",
                "conviction": 0.92
            }
        }


# ══════════════════════════════════════════════════════════════════════════════
# CODER OUTPUT (Code Generation)
# ══════════════════════════════════════════════════════════════════════════════

class CodeGeneration(BaseModel):
    """One piece of generated code."""
    subtask_id: str
    code: str = Field(..., min_length=1)
    language: str = Field(default="python", description="Programming language")
    vuln_weighted_prompt: str = Field(default="", description="The PPO-optimized prompt used for generation")
    model_used: str = Field(default="claude-sonnet-4-20250514")
    latency_ms: int = Field(default=0, ge=0)

    class Config:
        json_schema_extra = {
            "example": {
                "subtask_id": "sub001",
                "code": "import bcrypt\nhashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())",
                "language": "python",
                "vuln_weighted_prompt": "Use bcrypt for password hashing. Avoid plaintext storage.",
                "model_used": "claude-sonnet-4-20250514",
                "latency_ms": 1250
            }
        }


class CoderOutput(BaseModel):
    """Output from Coder agent — code blocks."""
    code_blocks: List[CodeGeneration] = Field(..., min_items=1)
    security_rationale: str = Field(..., min_length=10)
    conviction: float = Field(default=0.85, ge=0.0, le=1.0)

    class Config:
        json_schema_extra = {
            "example": {
                "code_blocks": [{"subtask_id": "sub001", "code": "...", "language": "python", "model_used": "claude-sonnet-4-20250514", "latency_ms": 1250}],
                "security_rationale": "Used bcrypt for password hashing, input validation on all endpoints",
                "conviction": 0.88
            }
        }


# ══════════════════════════════════════════════════════════════════════════════
# AUDITOR OUTPUT (Security Findings)
# ══════════════════════════════════════════════════════════════════════════════

class AuditFinding(BaseModel):
    """One security finding."""
    code_location: str = Field(..., description="line:col or file:function")
    finding: str = Field(..., min_length=5, max_length=500)
    cve_references: List[str] = Field(default_factory=list)
    severity: Severity
    source: AuditSource
    remediation: str = Field(..., min_length=5, max_length=1000)
    confidence: float = Field(default=0.85, ge=0.0, le=1.0)

    class Config:
        json_schema_extra = {
            "example": {
                "code_location": "line 42",
                "finding": "SQL injection vulnerability in query string construction",
                "cve_references": ["CVE-2019-9193"],
                "severity": "CRITICAL",
                "source": "semgrep",
                "remediation": "Use parameterized queries with ? placeholders",
                "confidence": 1.0
            }
        }


class AuditorOutput(BaseModel):
    """Output from Auditor agent — security audit results."""
    findings: List[AuditFinding] = Field(default_factory=list)
    remediation_suggestions: List[str] = Field(default_factory=list)
    vulnerability_count_by_severity: Dict[str, int] = Field(default_factory=dict)
    conviction: float = Field(default=0.85, ge=0.0, le=1.0)

    class Config:
        json_schema_extra = {
            "example": {
                "findings": [{"code_location": "line 42", "finding": "...", "severity": "CRITICAL", "source": "semgrep", "remediation": "..."}],
                "remediation_suggestions": ["Use parameterized queries", "Add input validation"],
                "vulnerability_count_by_severity": {"CRITICAL": 1, "HIGH": 0, "MEDIUM": 1, "LOW": 0},
                "conviction": 0.92
            }
        }


# ══════════════════════════════════════════════════════════════════════════════
# RL FEEDBACK LOOP (Policy Updates)
# ══════════════════════════════════════════════════════════════════════════════

class PromptPolicyState(BaseModel):
    """Current learned prompt token distribution (PPO state)."""
    policy_version: str = Field(default="v0", description="e.g., v0, v1, v2")
    learned_tokens: Dict[str, float] = Field(default_factory=dict, description="token_id -> probability")
    update_count: int = Field(default=0, ge=0)
    last_updated: datetime = Field(default_factory=datetime.now)
    vuln_improvement_pct: float = Field(default=0.0, ge=0.0, le=100.0)

    class Config:
        json_schema_extra = {
            "example": {
                "policy_version": "v5",
                "learned_tokens": {"auth_check": 0.15, "input_validation": 0.12, "sql_parameterize": 0.18},
                "update_count": 5,
                "last_updated": "2026-06-04T10:30:00",
                "vuln_improvement_pct": 18.5
            }
        }


class RLRewardSignal(BaseModel):
    """Reward computed for RL training — no LLM retraining required."""
    vuln_reduction: float = Field(default=0.0, ge=0.0, le=1.0, description="Fewer vulns = higher")
    code_quality: float = Field(default=0.5, ge=0.0, le=1.0, description="Structure, readability")
    security_debt_added: float = Field(default=0.0, ge=0.0, le=1.0, description="Cost of findings")
    total_reward: float = Field(default=0.0, description="Weighted sum: 0.5*vuln + 0.3*quality - 0.2*debt")
    timestamp: datetime = Field(default_factory=datetime.now)
    policy_version: str = Field(default="v0")

    class Config:
        json_schema_extra = {
            "example": {
                "vuln_reduction": 0.8,
                "code_quality": 0.75,
                "security_debt_added": 0.1,
                "total_reward": 0.68,
                "timestamp": "2026-06-04T10:30:00",
                "policy_version": "v4"
            }
        }


# ══════════════════════════════════════════════════════════════════════════════
# FINAL DECISION OUTPUT
# ══════════════════════════════════════════════════════════════════════════════

class RiskDecision(BaseModel):
    """Final DEVGUARD recommendation."""
    decision_id: str = Field(default_factory=lambda: f"DEC-{uuid.uuid4().hex[:8]}")
    task_id: str
    verdict: str = Field(description="APPROVE, WARN, or REJECT")
    security_score: float = Field(ge=0.0, le=100.0, description="0-100 security rating")
    reasons: List[str] = Field(default_factory=list)
    recommended_fixes: List[str] = Field(default_factory=list)
    audit_trail: List[Dict[str, Any]] = Field(default_factory=list)
    total_latency_ms: int = Field(default=0, ge=0)
    timestamp: datetime = Field(default_factory=datetime.now)

    class Config:
        json_schema_extra = {
            "example": {
                "decision_id": "DEC-a1b2c3d4",
                "task_id": "task123",
                "verdict": "WARN",
                "security_score": 62.5,
                "reasons": ["SQL injection risk", "Missing input validation"],
                "recommended_fixes": ["Use parameterized queries", "Add input sanitization"],
                "audit_trail": [{"step": "architect", "status": "complete"}],
                "total_latency_ms": 3500,
                "timestamp": "2026-06-04T10:30:00"
            }
        }
