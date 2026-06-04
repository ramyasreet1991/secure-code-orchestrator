"""
DEVGUARD — Secure Code Generation with RL Feedback Loop

Multi-agent orchestration:
- Architect: Decompose task into security-aware subtasks
- Coder: Generate code using PPO-optimized prompts
- Auditor: Scan code via Semgrep + RAG (CVE similarity)
- RL Update: Improve prompts daily via PPO without LLM retraining

Architecture: LangGraph + Pydantic + MCP + A2A + PostgreSQL
"""

__version__ = "1.0.0"
__author__ = "JPMC Secure Code Generation Team"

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

__all__ = [
    "SecuritySurfaceArea",
    "Severity",
    "AuditSource",
    "Subtask",
    "ArchitectOutput",
    "CodeGeneration",
    "CoderOutput",
    "AuditFinding",
    "AuditorOutput",
    "PromptPolicyState",
    "RLRewardSignal",
    "RiskDecision",
]
