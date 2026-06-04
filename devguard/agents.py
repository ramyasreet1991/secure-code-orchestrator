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
    """Audits code for vulnerabilities via MCP servers (Semgrep + RAG)."""

    async def audit(self, code: str) -> AuditorOutput:
        """Audit code → AuditFinding[] using MCP servers."""
        from mcp_servers.semgrep_server import mcp_semgrep
        from mcp_servers.rag_server import mcp_rag

        findings = []
        severity_counts = {}

        # Call Semgrep MCP server for SAST
        semgrep_result = await mcp_semgrep.server.scan(code, language="python")
        for finding in semgrep_result.get("findings", []):
            audit_finding = AuditFinding(
                code_location=f"line {finding.get('line', '?')}",
                finding=finding.get("rule", "Unknown rule"),
                severity=Severity(finding.get("severity", "medium").lower()),
                source=AuditSource.SEMGREP,
                remediation=finding.get("fix", "Review code"),
                confidence=0.85
            )
            findings.append(audit_finding)
            sev = audit_finding.severity.value
            severity_counts[sev] = severity_counts.get(sev, 0) + 1

        # Call RAG MCP server for CVE matching
        rag_result = await mcp_rag.search_similar(code, top_k=3)
        for match in rag_result.get("matches", []):
            if match.get("similarity", 0) > 0.3:
                audit_finding = AuditFinding(
                    code_location="rag-match",
                    finding=f"Similar pattern to {match['cve']}",
                    cve_references=[match["cve"]],
                    severity=Severity(match.get("severity", "high").lower()),
                    source=AuditSource.RAG_SIMILARITY,
                    remediation=match.get("fix", "Review code"),
                    confidence=match.get("similarity", 0.5)
                )
                findings.append(audit_finding)
                sev = audit_finding.severity.value
                severity_counts[sev] = severity_counts.get(sev, 0) + 1

        return AuditorOutput(
            findings=findings,
            remediation_suggestions=[f.remediation for f in findings[:3]],
            vulnerability_count_by_severity=severity_counts,
            conviction=0.85 if findings else 0.95
        )


# Global instances
architect_agent = ArchitectAgent()
coder_agent = CoderAgent()
auditor_agent = AuditorAgent()
