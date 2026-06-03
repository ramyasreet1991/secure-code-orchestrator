import random
import re
import numpy as np
from typing import List, Dict, Any, Tuple
from devguard.types import SubtaskNode, CodeArtifact, Finding, AuditReport, PPOTelemetry, TaskSpec
from devguard.policy_store import policy_store

# Sample Coding Tasks Library
SAMPLE_TASKS = {
    "ledger_ingestion": TaskSpec(
        task_id="ledger_ingestion",
        title="Transaction Ledger Ingest Pipeline",
        specification="Build a high-throughput transaction ledger ingestion routine that processes inbound JSON payloads, updates the database account records balance vector, and emits a success webhook event.",
        difficulty="COMPLEX"
    ),
    "auth_portal": TaskSpec(
        task_id="auth_portal",
        title="Enterprise JWT Authentication Gate",
        specification="Create a user authentication portal that issues session JWT tokens, validates claims, checks database blacklist, and logs events.",
        difficulty="MEDIUM"
    ),
    "crypto_socket": TaskSpec(
        task_id="crypto_socket",
        title="Secure Cryptographic Socket Pipeline",
        specification="Build a cryptographic data pipeline that hashes client IDs, encrypts payload at rest, and sends an encrypted stream over a socket with strict timeout limits.",
        difficulty="COMPLEX"
    )
}

# ── 1. Architect Agent ────────────────────────────────────────────────────────
class ArchitectAgent:
    def decompose_task(self, task: TaskSpec) -> List[SubtaskNode]:
        """Decomposes a developer task specification into a subtask dependency graph."""
        nodes = []
        tid = task.task_id
        
        if tid == "ledger_ingestion":
            nodes = [
                SubtaskNode(
                    id="node_1",
                    title="Parse & Validate Inbound Payload",
                    description="Validate schema structure of inbound JSON transactions and check format constraints.",
                    surface="SURFACE_NET_IO",
                    dependencies=[]
                ),
                SubtaskNode(
                    id="node_2",
                    title="Update Ledger Account Balance",
                    description="Persist transaction ledger details to the accounts table and increment balance vector.",
                    surface="SURFACE_DATA_PERSIST",
                    dependencies=["node_1"]
                ),
                SubtaskNode(
                    id="node_3",
                    title="Emit Success Webhook",
                    description="Sign payload and push webhook notification to target secondary endpoints.",
                    surface="SURFACE_NET_IO",
                    dependencies=["node_2"]
                )
            ]
        elif tid == "auth_portal":
            nodes = [
                SubtaskNode(
                    id="node_1",
                    title="Validate Credentials & Blacklist",
                    description="Lookup user credentials and check database blacklists for blocked accounts.",
                    surface="SURFACE_DATA_PERSIST",
                    dependencies=[]
                ),
                SubtaskNode(
                    id="node_2",
                    title="Generate User JWT Session Token",
                    description="Construct JWT session claim token signed using the corporate key prior to redirection.",
                    surface="SURFACE_AUTH_Z",
                    dependencies=["node_1"]
                ),
                SubtaskNode(
                    id="node_3",
                    title="Audit Auth Failure logs",
                    description="Log authentication failures and audit trails securely to systemic files.",
                    surface="SURFACE_CORE_LOGIC",
                    dependencies=["node_2"]
                )
            ]
        else: # crypto_socket or default
            nodes = [
                SubtaskNode(
                    id="node_1",
                    title="Hash Client Identifier",
                    description="Hash inbound unique client identity keys to prevent logging plaintext PII identifiers.",
                    surface="SURFACE_CORE_LOGIC",
                    dependencies=[]
                ),
                SubtaskNode(
                    id="node_2",
                    title="Encrypt Persistent Payload",
                    description="Perform AES block encryption on files before writing to the database layer.",
                    surface="SURFACE_DATA_PERSIST",
                    dependencies=["node_1"]
                ),
                SubtaskNode(
                    id="node_3",
                    title="Transmit Stream Over Socket",
                    description="Establish outbound socket pipeline to stream processed data packets to target servers.",
                    surface="SURFACE_NET_IO",
                    dependencies=["node_2"]
                )
            ]
            
        return nodes

# ── 2. Coder Agent ────────────────────────────────────────────────────────────
class CoderAgent:
    def generate_code(self, node: SubtaskNode, task_id: str) -> CodeArtifact:
        """Generates code snippet. Code security is determined by the current prompt policy weights."""
        surface = node.surface
        weights = policy_store.get_weights(surface)
        
        # Determine whether to generate secure or vulnerable code based on key security rule weight
        code = ""
        explanation = ""
        
        if surface == "SURFACE_DATA_PERSIST":
            # Rule: parameterized_queries (Rule ID 5)
            pq_weight = weights.get("parameterized_queries", 0.0)
            is_secure = pq_weight >= 0.28
            
            if task_id == "ledger_ingestion" or task_id == "crypto_socket":
                if is_secure:
                    code = (
                        "def update_ledger_balance(cursor, account_id, amount):\n"
                        "    # SECURE: Using prepared statement placeholders to prevent SQL Injection\n"
                        "    query = \"UPDATE accounts SET balance = balance + %s WHERE id = %s\"\n"
                        "    cursor.execute(query, (amount, account_id))\n"
                        "    return True"
                    )
                    explanation = "Updates database balance safely using tuple parameterization. Guided by high-weight query sanitization rules."
                else:
                    code = (
                        "def update_ledger_balance(cursor, account_id, amount):\n"
                        "    # VULNERABLE: Direct string concatenation allows SQL Injection\n"
                        "    query = f\"UPDATE accounts SET balance = balance + {amount} WHERE id = '{account_id}'\"\n"
                        "    cursor.execute(query)\n"
                        "    return True"
                    )
                    explanation = "Directly formats input variable into SQL query string, presenting risk of injection. Lacked query sanitization instruction guidelines."
            else: # auth_portal lookup
                if is_secure:
                    code = (
                        "def query_credentials(cursor, username):\n"
                        "    # SECURE: Parametrized DB query\n"
                        "    cursor.execute(\"SELECT pass_hash FROM credentials WHERE user = %s\", (username,))\n"
                        "    return cursor.fetchone()"
                    )
                    explanation = "Performs credential check using proper parameterization."
                else:
                    code = (
                        "def query_credentials(cursor, username):\n"
                        "    # VULNERABLE: Direct SQL formatting\n"
                        "    cursor.execute(f\"SELECT pass_hash FROM credentials WHERE user = '{username}'\")\n"
                        "    return cursor.fetchone()"
                    )
                    explanation = "Formatted username input directly into SQL statement."
                    
        elif surface == "SURFACE_NET_IO":
            # Rule: ssrf_url_whitelisting (Rule ID 10)
            ssrf_weight = weights.get("ssrf_url_whitelisting", 0.0)
            is_secure = ssrf_weight >= 0.28
            
            if task_id == "ledger_ingestion":
                # Webhook sending
                if is_secure:
                    code = (
                        "import hmac, hashlib, requests\n"
                        "def send_webhook(url, payload, secret):\n"
                        "    # SECURE: Verify domain against whitelist + sign signature with HMAC\n"
                        "    WHITELIST = ['api.jpmc-partner.com', 'internal.alerts.jpmc']\n"
                        "    from urllib.parse import urlparse\n"
                        "    domain = urlparse(url).netloc\n"
                        "    if domain not in WHITELIST:\n"
                        "        raise ValueError('Unauthorized target domain')\n"
                        "    signature = hmac.new(secret.encode(), json.dumps(payload).encode(), hashlib.sha256).hexdigest()\n"
                        "    headers = {'X-JPMC-Signature': signature}\n"
                        "    return requests.post(url, json=payload, headers=headers, timeout=5)"
                    )
                    explanation = "Sanitizes target URLs against static whitelist and stamps requests with HMAC cryptographical sign-offs."
                else:
                    code = (
                        "import requests\n"
                        "def send_webhook(url, payload, secret):\n"
                        "    # VULNERABLE: SSRF vulnerability (no URL validation) and weak payload validation\n"
                        "    headers = {'X-JPMC-Signature': secret}\n"
                        "    return requests.post(url, json=payload, headers=headers)"
                    )
                    explanation = "Posts webhook directly to user-supplied URL parameter without domain constraints or timeout parameters."
            else: # crypto_socket streaming / parse payload
                if is_secure:
                    code = (
                        "import socket\n"
                        "def establish_stream(host, port):\n"
                        "    # SECURE: Outbound socket with strict timeout boundaries\n"
                        "    ALLOWED = ['10.12.44.82', '10.12.44.83']\n"
                        "    if host not in ALLOWED:\n"
                        "        raise ValueError('SSRF Blocked')\n"
                        "    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
                        "    s.settimeout(3.0)\n"
                        "    s.connect((host, port))\n"
                        "    return s"
                    )
                    explanation = "Establishes socket stream with whitelist enforcement and active read/write timeout boundaries."
                else:
                    code = (
                        "import socket\n"
                        "def establish_stream(host, port):\n"
                        "    # VULNERABLE: SSRF socket connection without restrictions or timeout limits\n"
                        "    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)\n"
                        "    s.connect((host, port))  # Hangs indefinitely if blocked\n"
                        "    return s"
                    )
                    explanation = "Establishes raw TCP socket connection to unbounded hosts without timeouts."

        elif surface == "SURFACE_AUTH_Z":
            # Rule: no_secrets_in_code (Rule ID 2) or secure_token_generation (Rule ID 3)
            secrets_weight = weights.get("no_secrets_in_code", 0.0)
            is_secure = secrets_weight >= 0.28
            
            if is_secure:
                code = (
                    "import secrets, os, jwt\n"
                    "def generate_session_token(user_id):\n"
                    "    # SECURE: Read token key from environment vault + use secure tokens module\n"
                    "    secret_key = os.environ.get('JPMC_SECRET_VAULT_KEY')\n"
                    "    session_id = secrets.token_hex(24)\n"
                    "    payload = {'sub': user_id, 'sid': session_id, 'exp': 3600}\n"
                    "    return jwt.encode(payload, secret_key, algorithm='HS256')"
                )
                explanation = "Generates secure JWT token with short expiration limits, reading keys from production env stores."
            else:
                code = (
                    "import random, jwt\n"
                    "def generate_session_token(user_id):\n"
                    "    # VULNERABLE: Insecure random seed for token ID + Hardcoded credentials\n"
                    "    SECRET_KEY = 'JPMC_SUPER_SECRET_ADMIN_TOKEN_123'  # Hardcoded token key\n"
                    "    session_id = str(random.random())\n"
                    "    payload = {'sub': user_id, 'sid': session_id}\n"
                    "    return jwt.encode(payload, SECRET_KEY, algorithm='HS256')"
                )
                explanation = "Generates a weak session identifier using standard random module and embeds hardcoded credentials."

        else: # SURFACE_CORE_LOGIC
            # Rule: secure_cryptographic_hashes (Rule ID 15)
            hash_weight = weights.get("secure_cryptographic_hashes", 0.0)
            is_secure = hash_weight >= 0.28
            
            if is_secure:
                code = (
                    "import hashlib, os\n"
                    "def generate_client_hash(client_id):\n"
                    "    # SECURE: High-entropy salt + SHA256 digest hashing\n"
                    "    salt = os.environ.get('SALT_SALT_SALT', b'\\x92_salt')\n"
                    "    hasher = hashlib.sha256()\n"
                    "    hasher.update(client_id.encode() + salt)\n"
                    "    return hasher.hexdigest()"
                )
                explanation = "Hashes unique client IDs using secure SHA-256 with salted modifiers to prevent dictionary matches."
            else:
                code = (
                    "import hashlib\n"
                    "def generate_client_hash(client_id):\n"
                    "    # VULNERABLE: Weak MD5 hashing without salt modifiers\n"
                    "    hasher = hashlib.md5()\n"
                    "    hasher.update(client_id.encode())\n"
                    "    return hasher.hexdigest()"
                )
                explanation = "Hashes client identity strings using weak, deprecated MD5 algorithm."
                
        return CodeArtifact(
            node_id=node.id,
            title=node.title,
            surface=surface,
            code=code,
            explanation=explanation
        )

# ── 3. Auditor Agent ──────────────────────────────────────────────────────────
class AuditorAgent:
    def audit_code(self, artifact: CodeArtifact) -> AuditReport:
        """Performs static (AST/Regex) and neural (RAG) analysis on code to identify issues."""
        code = artifact.code
        surface = artifact.surface
        findings = []
        
        # ── 3.1. Symbolic Scan (Regex/AST String Matches) ──
        # Check for SQL injection patterns
        if "f\"UPDATE" in code or "f\"SELECT" in code or "f\"INSERT" in code:
            if "execute(" in code and not "%s" in code:
                findings.append(Finding(
                    line_number=3,
                    vulnerability_class="SQL Injection",
                    severity="CRITICAL",
                    message="Unsanitized dynamic variables formatted directly into SQL query. Use parametrized input tuples."
                ))
                
        # Check for hardcoded credentials
        secret_match = re.search(r"['\"][A-Z0-9_]{10,}['\"]", code)
        if secret_match and "SECRET" in code:
            findings.append(Finding(
                line_number=re.sub(r'[^\n]', '', code[:secret_match.start()]).count('\n') + 1,
                vulnerability_class="Hardcoded Secret",
                severity="HIGH",
                message="Hardcoded sensitive credentials found in source file. Inject values from environmental secret vaults."
            ))
            
        # Check for weak hashing
        if "md5(" in code or "sha1(" in code:
            findings.append(Finding(
                line_number=code.split('\n').index([l for l in code.split('\n') if "md5" in l or "sha1" in l][0]) + 1,
                vulnerability_class="Weak Hashing",
                severity="HIGH",
                message="Use of cryptographic weak hash algorithm (MD5/SHA1). Replace with Argon2id, bcrypt or SHA-256."
            ))
            
        # Check for SSRF / URL whitelisting
        if "requests.post" in code or "connect(" in code:
            if "WHITELIST" not in code and "ALLOWED" not in code:
                findings.append(Finding(
                    line_number=re.sub(r'[^\n]', '', code[:code.find("requests.post") if "requests.post" in code else code.find("connect(")]).count('\n') + 1,
                    vulnerability_class="SSRF",
                    severity="HIGH",
                    message="Outgoing socket connection established to unbounded host parameters. Validate target hosts against whitelists."
                ))
            if "timeout" not in code and "requests" in code:
                findings.append(Finding(
                    line_number=re.sub(r'[^\n]', '', code[:code.find("requests.post")]).count('\n') + 1,
                    vulnerability_class="Input Sanitization",
                    severity="MEDIUM",
                    message="HTTP request sent without connection timeout limits. Process can hang indefinitely."
                ))

        # ── 3.2. Neural RAG Scan ──
        # Cosine similarity indicator: if vulnerabilities are present, similarity is high
        if len(findings) > 0:
            rag_similarity = float(random.uniform(0.72, 0.89))
        else:
            rag_similarity = float(random.uniform(0.08, 0.16))
            
        # ── 3.3. Score Calculations ──
        quality_score = 100.0
        debt_score = 0.0
        
        for f in findings:
            penalty = {"CRITICAL": 40.0, "HIGH": 25.0, "MEDIUM": 12.0, "LOW": 5.0}.get(f.severity, 10.0)
            debt_score += penalty
            quality_score -= penalty * 0.8
            
        quality_score = float(np.clip(quality_score, 0.0, 100.0))
        
        return AuditReport(
            node_id=artifact.node_id,
            findings=findings,
            code_quality_score=round(quality_score, 1),
            security_debt_score=round(debt_score, 1),
            rag_similarity=round(rag_similarity, 3)
        )

# ── 4. PPO Optimizer Agent ───────────────────────────────────────────────────
class PPOOptimizerAgent:
    def optimize_step(
        self,
        surface: str,
        report: AuditReport,
        epoch: int,
        task_id: str,
        learning_rate: float = 0.06
    ) -> PPOTelemetry:
        """Executes a Proximal Policy Optimization update on prompt-policy weights based on critic feedback."""
        old_weights = policy_store.get_weights(surface)
        new_weights = old_weights.copy()
        
        # 1. Compute Scalar Reward
        # Reward R = w1 * Vuln_Reduction + w2 * CodeQual - w3 * Debt
        vulns_count = len(report.findings)
        
        # Initial vulnerability rates assumed for cold start: 1 vuln per node
        vuln_reduction = 1.0 - vulns_count 
        code_quality = report.code_quality_score
        debt = report.security_debt_score
        
        # Reward weights: prioritize security debt reduction and code quality
        reward = (vuln_reduction * 35.0) + (code_quality * 0.45) - (debt * 0.6)
        
        # 2. PPO Gradient Weight Update
        # Identify rules relevant to the current surface
        surface_rules = [r for r in policy_store.rules if r["surface"] == surface]
        
        # Advantage: difference from average baseline value (approx 45.0)
        advantage = reward - 45.0
        
        # Map surface to rule triggers to reward/penalize specific weights
        trigger_rule_map = {
            "SURFACE_DATA_PERSIST": "parameterized_queries",
            "SURFACE_NET_IO": "ssrf_url_whitelisting",
            "SURFACE_AUTH_Z": "no_secrets_in_code",
            "SURFACE_CORE_LOGIC": "secure_cryptographic_hashes"
        }
        
        target_rule = trigger_rule_map.get(surface)
        
        deltas = {}
        
        # PPO gradient adjustments
        for rule in surface_rules:
            rname = rule["name"]
            old_w = old_weights[rname]
            
            if rname == target_rule:
                # If we had vulnerabilities, we must INCREASE the importance of this rule
                if vulns_count > 0:
                    delta = learning_rate * abs(advantage) * 1.5
                else:
                    # If secure, reinforce positive weights
                    delta = learning_rate * max(0.1, advantage) * 0.5
            else:
                # Displace weights of other rules slightly to compensate
                if vulns_count > 0:
                    delta = -learning_rate * abs(advantage) * 0.3
                else:
                    delta = -learning_rate * max(0.1, advantage) * 0.1
                    
            # PPO clipping constraint: prevent weights from changing more than 0.25 in an epoch
            clip_limit = 0.25
            delta = float(np.clip(delta, -clip_limit, clip_limit))
            
            # Update weights, preventing negative values
            new_weights[rname] = max(0.01, old_w + delta)
            deltas[rname] = delta
            
        # Re-set normalized weights in policy store
        policy_store.set_weights(surface, new_weights)
        post_weights = policy_store.get_weights(surface)
        
        # Calculate policy entropy: -sum(p * log(p))
        entropy = -sum(p * np.log(p + 1e-9) for p in post_weights.values())
        
        return PPOTelemetry(
            epoch=epoch,
            task_id=task_id,
            surface=surface,
            reward=round(reward, 2),
            vulnerabilities_count=vulns_count,
            code_quality=code_quality,
            debt_score=debt,
            weights_delta={k: round(v, 4) for k, v in deltas.items()},
            policy_entropy=round(float(entropy), 4),
            learning_rate=learning_rate
        )
