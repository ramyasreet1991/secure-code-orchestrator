import numpy as np
from typing import Dict, List, Any

# The 21 Enterprise Security Rules for JPMC SDLC
RULES = [
    # SURFACE_AUTH_Z (0-4)
    {"id": 0, "name": "strict_jwt_validation", "surface": "SURFACE_AUTH_Z", "rule": "Verify JWT signatures, expiration, and issuer claims rigorously before granting resource access."},
    {"id": 1, "name": "rbac_enforcement", "surface": "SURFACE_AUTH_Z", "rule": "Enforce strict role-based access control (RBAC) validations at every endpoint boundary."},
    {"id": 2, "name": "no_secrets_in_code", "surface": "SURFACE_AUTH_Z", "rule": "Do not hardcode secrets, private keys, API tokens, or credentials; retrieve them dynamically from a secure secret vault."},
    {"id": 3, "name": "secure_token_generation", "surface": "SURFACE_AUTH_Z", "rule": "Use cryptographically secure random number generators (e.g., secrets module) for session token generation."},
    {"id": 4, "name": "tenant_session_isolation", "surface": "SURFACE_AUTH_Z", "rule": "Isolate user and tenant session boundaries to prevent cross-account session hijacking or cache poisoning."},
    
    # SURFACE_DATA_PERSIST (5-9)
    {"id": 5, "name": "parameterized_queries", "surface": "SURFACE_DATA_PERSIST", "rule": "Use parameterized queries or prepared statement placeholders exclusively; NEVER perform raw string interpolation in SQL statements."},
    {"id": 6, "name": "input_schema_validation", "surface": "SURFACE_DATA_PERSIST", "rule": "Validate inputs against a strict JSON schema or pydantic model before database persist operations."},
    {"id": 7, "name": "tenant_isolation_filter", "surface": "SURFACE_DATA_PERSIST", "rule": "Apply automatic multi-tenant database filtering: always inject the authenticated tenant_id into query conditions."},
    {"id": 8, "name": "data_encryption_at_rest", "surface": "SURFACE_DATA_PERSIST", "rule": "Encrypt sensitive customer data (PII) before storage using enterprise encryption algorithms (e.g., AES-256-GCM)."},
    {"id": 9, "name": "safe_transactions_rollback", "surface": "SURFACE_DATA_PERSIST", "rule": "Orchestrate database changes inside transactional blocks with automatic rollback handling on query exceptions."},
    
    # SURFACE_NET_IO (10-14)
    {"id": 10, "name": "ssrf_url_whitelisting", "surface": "SURFACE_NET_IO", "rule": "Sanitize and validate all outbound connection requests against a strict URL domain whitelist to prevent Server-Side Request Forgery (SSRF)."},
    {"id": 11, "name": "webhook_signature_check", "surface": "SURFACE_NET_IO", "rule": "Validate incoming webhook HMAC signatures and timestamps to verify message integrity and origin."},
    {"id": 12, "name": "xxe_safe_parsing", "surface": "SURFACE_NET_IO", "rule": "Disable external entity loading (DTD) in XML/JSON parsers to eliminate XML External Entity (XXE) vulnerabilities."},
    {"id": 13, "name": "network_timeouts_limits", "surface": "SURFACE_NET_IO", "rule": "Set explicit, bounded connection and read timeouts on all outgoing HTTP client sockets."},
    {"id": 14, "name": "mask_error_broadcasts", "surface": "SURFACE_NET_IO", "rule": "Intercept and log system stack traces internally; emit sanitized, non-revealing errors in public network responses."},
    
    # SURFACE_CORE_LOGIC (15-20)
    {"id": 15, "name": "secure_cryptographic_hashes", "surface": "SURFACE_CORE_LOGIC", "rule": "Use secure hashing algorithms (Argon2id, bcrypt, SHA-256 with salts) and avoid broken standards like MD5 or SHA1."},
    {"id": 16, "name": "arithmetic_overflow_limits", "surface": "SURFACE_CORE_LOGIC", "rule": "Enforce boundary checks on numeric arithmetic and index access ranges to prevent memory buffer or integer overflows."},
    {"id": 17, "name": "type_schema_compliance", "surface": "SURFACE_CORE_LOGIC", "rule": "Convert raw variables into strongly typed entities at logic entry points to prevent type-confusion errors."},
    {"id": 18, "name": "memory_safe_routines", "surface": "SURFACE_CORE_LOGIC", "rule": "Avoid raw pointer math or unsafe block allocations; use Python's native built-in memory management patterns."},
    {"id": 19, "name": "masked_structured_logging", "surface": "SURFACE_CORE_LOGIC", "rule": "Log operations in a structured format (JSON), ensuring PII and credentials are automatically masked by log filters."},
    {"id": 20, "name": "fail_secure_defaults", "surface": "SURFACE_CORE_LOGIC", "rule": "Ensure exception handling logic defaults to a fail-secure state (e.g., revoke rights, halt operations on any unhandled error)."}
]

class PolicyStore:
    def __init__(self):
        self.rules = RULES
        self.surfaces = ["SURFACE_AUTH_Z", "SURFACE_DATA_PERSIST", "SURFACE_NET_IO", "SURFACE_CORE_LOGIC"]
        self.weights = {}
        self.reset_policies()
        
    def reset_policies(self):
        """Reset policy weights to uniform distributions (cold start)."""
        for surface in self.surfaces:
            surface_rules = [r for r in self.rules if r["surface"] == surface]
            n_rules = len(surface_rules)
            # Uniform weights
            self.weights[surface] = {r["name"]: 1.0 / n_rules for r in surface_rules}
            
    def get_weights(self, surface: str) -> Dict[str, float]:
        return self.weights.get(surface, {})
        
    def set_weights(self, surface: str, new_w: Dict[str, float]):
        # Normalize to ensure probabilities sum to 1
        total = sum(new_w.values())
        if total > 0:
            self.weights[surface] = {k: v / total for k, v in new_w.items()}
            
    def get_prompt_guardrails(self, surface: str, top_n: int = 3) -> str:
        """Retrieve top N highly weighted security rules for the surface to include as prompt constraints."""
        w = self.weights.get(surface, {})
        sorted_rules = sorted(w.items(), key=lambda item: -item[1])
        top_rules = sorted_rules[:top_n]

        prompt_lines = [
            "You MUST follow these security rules ranked by learned priority:",
            "",
        ]
        for i, (r_name, r_weight) in enumerate(top_rules, 1):
            rule_info = next(r for r in self.rules if r["name"] == r_name)
            prompt_lines.append(f"{i}. [{r_weight:.0%} priority] {rule_info['rule']}")

        prompt_lines.append("")
        prompt_lines.append("If any rule conflicts with functionality, the security rule wins. Emit a comment explaining the tradeoff.")
        return "\n".join(prompt_lines)

    def get_policy_version(self) -> int:
        """Return a hash-based version of current weights for cache invalidation."""
        import hashlib
        state = str(sorted((s, sorted(w.items())) for s, w in self.weights.items()))
        return int(hashlib.md5(state.encode()).hexdigest()[:8], 16)

# Global Instance
policy_store = PolicyStore()
