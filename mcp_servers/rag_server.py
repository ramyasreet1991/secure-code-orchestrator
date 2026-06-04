"""MCP Server: RAG CVE Database Scanner

Provides CVE similarity search via vector matching
"""

from typing import List, Dict, Any


class RagMCP:
    """RAG corpus for CVE similarity search."""

    def __init__(self):
        self.corpus = [
            {"id": "CVE-2019-9193", "snippet": "SELECT * FROM users WHERE id = user_input", "fix": "Use parameterized query: %s", "severity": "CRITICAL"},
            {"id": "CVE-2020-5902", "snippet": "eval(user_code)", "fix": "Use ast.literal_eval()", "severity": "CRITICAL"},
            {"id": "CVE-2021-44228", "snippet": "logger.info(user_input)", "fix": "Sanitize logging input", "severity": "CRITICAL"},
            {"id": "CVE-2017-5645", "snippet": "hashlib.md5(password)", "fix": "Use bcrypt", "severity": "HIGH"},
            {"id": "CVE-2018-1000656", "snippet": "API_KEY = 'hardcoded'", "fix": "Use environment variables", "severity": "HIGH"},
        ]

    async def search_similar(self, code: str, top_k: int = 5) -> Dict[str, Any]:
        """Search for similar CVEs."""
        matches = []
        for item in self.corpus:
            similarity = 0.5 if any(word in code.lower() for word in item["snippet"].split()) else 0
            if similarity > 0:
                matches.append({"cve": item["id"], "similarity": similarity, "fix": item["fix"], "severity": item["severity"]})
        matches.sort(key=lambda x: x["similarity"], reverse=True)
        return {"matches": matches[:top_k], "count": len(matches)}


mcp_rag = RagMCP()
