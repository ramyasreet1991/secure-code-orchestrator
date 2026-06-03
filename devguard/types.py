from pydantic import BaseModel, Field
from typing import List, Dict, Any, Optional

class SubtaskNode(BaseModel):
    id: str
    title: str
    description: str
    surface: str  # SURFACE_AUTH_Z, SURFACE_DATA_PERSIST, SURFACE_NET_IO, SURFACE_CORE_LOGIC
    dependencies: List[str] = []

class TaskSpec(BaseModel):
    task_id: str
    title: str
    specification: str
    difficulty: str  # EASY, MEDIUM, COMPLEX

class CodeArtifact(BaseModel):
    node_id: str
    title: str
    surface: str
    code: str
    explanation: str

class Finding(BaseModel):
    line_number: int
    vulnerability_class: str  # SQL Injection, Hardcoded Secret, Weak Hashing, SSRF, Input Sanitization
    severity: str  # CRITICAL, HIGH, MEDIUM, LOW
    message: str
    is_false_positive: bool = False

class AuditReport(BaseModel):
    node_id: str
    findings: List[Finding] = []
    code_quality_score: float  # 0 to 100
    security_debt_score: float  # Penalty score sum
    rag_similarity: float  # Mock CVE cosine similarity score

class PPOTelemetry(BaseModel):
    epoch: int
    task_id: str
    surface: str
    reward: float
    vulnerabilities_count: int
    code_quality: float
    debt_score: float
    weights_delta: Dict[str, float]  # rule_name -> delta
    policy_entropy: float
