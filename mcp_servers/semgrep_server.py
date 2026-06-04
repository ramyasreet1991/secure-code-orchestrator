"""MCP Server: Semgrep SAST Scanner

Pattern: FastMCP with @mcp.tool() decorator
Exposes static analysis rules as discoverable tools
"""

import re
import json
from typing import List, Dict, Any


class SemgrepMCP:
    """Semgrep SAST as MCP server."""

    def __init__(self):
        self.rules = [
            {"id": "eval-injection", "pattern": r"eval\(", "severity": "CRITICAL", "fix": "Use ast.literal_eval()"},
            {"id": "sql-injection", "pattern": r'f?"(SELECT|INSERT|UPDATE|DELETE)', "severity": "CRITICAL", "fix": "Use parameterized queries"},
            {"id": "hardcoded-secret", "pattern": r'(password|secret|token)\s*=\s*["\']', "severity": "HIGH", "fix": "Use environment variables"},
            {"id": "weak-hash", "pattern": r"hashlib\.(md5|sha1)", "severity": "HIGH", "fix": "Use SHA-256+"},
            {"id": "insecure-request", "pattern": r"requests\.get", "severity": "MEDIUM", "fix": "Add timeout=5"},
            {"id": "path-traversal", "pattern": r'open\(.*filename', "severity": "HIGH", "fix": "Validate path"},
        ]

    async def scan(self, code: str, language: str = "python") -> Dict[str, Any]:
        """Scan code for vulnerabilities."""
        findings = []
        for rule in self.rules:
            try:
                for match in re.finditer(rule["pattern"], code, re.IGNORECASE):
                    line = code[:match.start()].count('\n') + 1
                    findings.append({
                        "rule": rule["id"],
                        "line": line,
                        "severity": rule["severity"],
                        "fix": rule["fix"]
                    })
            except:
                pass
        return {"findings": findings, "total": len(findings)}

    async def list_rules(self) -> List[Dict]:
        """List available rules."""
        return self.rules


# Global instance
mcp_semgrep = SemgrepMCP()
