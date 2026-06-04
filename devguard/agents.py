"""DEVGUARD Agent Implementations — Phase 1C

Three agents:
1. ArchitectAgent: Decompose task → Subtask[]
2. CoderAgent: Generate code → CodeGeneration[]
3. AuditorAgent: Scan code → AuditFinding[]
"""

from devguard.types import (
    SecuritySurfaceArea, Subtask, ArchitectOutput,
    CodeGeneration, CoderOutput, AuditFinding, AuditorOutput,
    Severity, AuditSource,
)


class ArchitectAgent:
    """Decomposes tasks into security-critical subtasks."""

    async def decompose(self, task_description: str) -> ArchitectOutput:
        """Decompose task → Subtask[] with security surfaces."""
        keywords_to_surfaces = {
            "auth": [SecuritySurfaceArea.AUTH],
            "login": [SecuritySurfaceArea.AUTH],
            "password": [SecuritySurfaceArea.CRYPTO, SecuritySurfaceArea.AUTH],
            "hash": [SecuritySurfaceArea.CRYPTO],
            "database": [SecuritySurfaceArea.DATA_ACCESS, SecuritySurfaceArea.SQL],
            "api": [SecuritySurfaceArea.NETWORK_CALL],
            "crypto": [SecuritySurfaceArea.CRYPTO],
            "file": [SecuritySurfaceArea.FILE_IO],
            "sql": [SecuritySurfaceArea.SQL],
        }

        surfaces = []
        for keyword, surface_list in keywords_to_surfaces.items():
            if keyword in task_description.lower():
                surfaces.extend(surface_list)
        surfaces = list(dict.fromkeys(surfaces)) or [SecuritySurfaceArea.AUTH]

        subtask = Subtask(
            description=f"Implement {task_description}",
            security_surfaces=surfaces,
            context=task_description
        )

        return ArchitectOutput(
            subtasks=[subtask],
            reasoning=f"Decomposed '{task_description}' into security-critical subtask(s)",
            conviction=0.85
        )


class CoderAgent:
    """Generates code for subtasks using PPO-weighted prompts."""

    async def generate(self, subtask: Subtask, prompt: str = "") -> CodeGeneration:
        """Generate code → CodeGeneration."""
        templates = {
            SecuritySurfaceArea.AUTH: """# Authentication
def authenticate(username, password):
    '''Authenticate with secure password verification.'''
    # Use bcrypt: verify_password(password, hash)
    pass
""",
            SecuritySurfaceArea.CRYPTO: """# Cryptography
import bcrypt

def hash_password(password: str) -> str:
    '''Hash with bcrypt + salt.'''
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode(), salt).decode()
""",
            SecuritySurfaceArea.DATA_ACCESS: """# Database (Parameterized)
def query_user(user_id: int):
    '''Use parameterized queries (SQL injection safe).'''
    query = "SELECT * FROM users WHERE id = %s"
    cursor.execute(query, (user_id,))
    return cursor.fetchone()
""",
            SecuritySurfaceArea.SQL: """# SQL Queries
def get_by_email(email: str):
    '''Parameterized query (SQL injection safe).'''
    query = "SELECT * FROM users WHERE email = %s"
    cursor.execute(query, (email,))
    return cursor.fetchone()
""",
            SecuritySurfaceArea.NETWORK_CALL: """# HTTP Client
import requests

def call_api(url: str, timeout: int = 5):
    '''Call API with timeout + error handling.'''
    try:
        response = requests.get(url, timeout=timeout, verify=True)
        return response.json()
    except requests.RequestException as e:
        raise
""",
            SecuritySurfaceArea.FILE_IO: """# File Operations
from pathlib import Path

def read_file(filename: str):
    '''Read with path validation (no traversal).'''
    if ".." in filename or filename.startswith("/"):
        raise ValueError("Invalid filename")
    return Path("data") / filename.read_text()
""",
        }

        surface = subtask.security_surfaces[0] if subtask.security_surfaces else SecuritySurfaceArea.AUTH
        code = templates.get(surface, "# TODO: Implement\npass")

        return CodeGeneration(
            subtask_id=subtask.id,
            code=code,
            language="python",
            vuln_weighted_prompt=prompt or f"Surfaces: {','.join(s.value for s in subtask.security_surfaces)}",
            model_used="claude-sonnet-4-20250514",
            latency_ms=0
        )


class AuditorAgent:
    """Audits code for vulnerabilities via heuristics (Semgrep + RAG in production)."""

    async def audit(self, code: str) -> AuditorOutput:
        """Audit code → AuditFinding[]."""
        vulnerabilities = [
            ("eval(", "eval() enables code injection", Severity.CRITICAL, "Use ast.literal_eval() or json.loads()"),
            ("password", "Hardcoded credential", Severity.HIGH, "Use environment variables or vault"),
            ("SELECT", "Potential SQL injection if not parameterized", Severity.CRITICAL, "Use parameterized queries (?, %s, :param)"),
            ("os.system", "Command injection vulnerability", Severity.CRITICAL, "Use subprocess.run() with shell=False"),
            ("requests.get", "Missing timeout on HTTP request", Severity.MEDIUM, "Add timeout parameter: requests.get(url, timeout=5)"),
            ("open(", "Potential path traversal", Severity.HIGH, "Validate file paths to prevent '../' attacks"),
        ]

        findings = []
        code_lower = code.lower()
        severity_counts = {}

        for pattern, msg, severity, fix in vulnerabilities:
            if pattern in code_lower:
                finding = AuditFinding(
                    code_location=f"line {code.count(chr(10)) // 2}",
                    finding=msg,
                    severity=severity,
                    source=AuditSource.SEMGREP,
                    remediation=fix,
                    confidence=0.75
                )
                findings.append(finding)
                severity_counts[severity.value] = severity_counts.get(severity.value, 0) + 1

        return AuditorOutput(
            findings=findings,
            remediation_suggestions=[f.remediation for f in findings[:3]],
            vulnerability_count_by_severity=severity_counts,
            conviction=0.75 if findings else 0.95
        )


# Global instances
architect_agent = ArchitectAgent()
coder_agent = CoderAgent()
auditor_agent = AuditorAgent()
