"""
DEVGUARD Orchestrator — LangGraph StateGraph Implementation

5-node state machine:
  Architect → Coder → Auditor → RL Update → Approval Gate (→ END)

Pattern: LangGraph StateGraph + Annotated accumulators + PostgreSQL checkpointing
"""

import asyncio
import time
from datetime import datetime
from typing import TypedDict, Annotated, List, Dict, Any, Optional
import operator

from langgraph.graph import StateGraph, END

from devguard.types import (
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
# STATE DEFINITION
# ══════════════════════════════════════════════════════════════════════════════

class DevguardState(TypedDict):
    """
    Complete state for DEVGUARD orchestration.

    Annotated[List, operator.add] fields are accumulators that APPEND (never overwrite).
    Other fields REPLACE on update.
    """
    # Input
    task_description: str
    task_id: str

    # Architect output
    subtasks: Annotated[List[Subtask], operator.add]
    architect_reasoning: str

    # Coder output
    code_blocks: Annotated[List[CodeGeneration], operator.add]
    coder_rationale: str

    # Auditor output
    audit_findings: Annotated[List[AuditFinding], operator.add]
    remediation_suggestions: Annotated[List[str], operator.add]

    # RL state
    policy_state: PromptPolicyState
    reward_signals: Annotated[List[RLRewardSignal], operator.add]

    # Control flow
    iteration_count: int
    human_approval_required: bool

    # Audit trail
    messages: Annotated[List[str], operator.add]
    tool_calls: Annotated[List[Dict[str, Any]], operator.add]

    # Timestamps
    start_time: float
    end_time: Optional[float]


# ══════════════════════════════════════════════════════════════════════════════
# ORCHESTRATOR CLASS
# ══════════════════════════════════════════════════════════════════════════════

class DevguardOrchestrator:
    """
    LangGraph-based orchestrator for secure code generation.

    Workflow:
    1. Architect: Decompose task → Subtask[]
    2. Coder: Generate code → CodeGeneration[] (using PPO prompt policy)
    3. Auditor: Scan code → AuditFinding[] (Semgrep + RAG)
    4. RL Update: Compute reward, update policy
    5. Approval Gate: Human review if critical findings
    """

    def __init__(self, checkpointer=None):
        """Initialize with optional PostgreSQL checkpointer."""
        self.checkpointer = checkpointer
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        """Build LangGraph StateGraph with 5 nodes."""
        graph = StateGraph(DevguardState)

        # Add nodes
        graph.add_node("architect", self._architect_node)
        graph.add_node("coder", self._coder_node)
        graph.add_node("auditor", self._auditor_node)
        graph.add_node("rl_update", self._rl_update_node)
        graph.add_node("approval_gate", self._approval_gate_node)

        # Define sequence
        graph.set_entry_point("architect")
        graph.add_edge("architect", "coder")
        graph.add_edge("coder", "auditor")
        graph.add_edge("auditor", "rl_update")

        # Conditional: if critical findings exist → approval_gate, else → end
        graph.add_conditional_edges(
            "rl_update",
            self._route_after_rl,
            {"approve": "approval_gate", "end": END}
        )
        graph.add_edge("approval_gate", END)

        # Compile with optional checkpointer
        kwargs = {}
        if self.checkpointer:
            kwargs["checkpointer"] = self.checkpointer

        return graph.compile(**kwargs)

    # ────────────────────────────────────────────────────────────────────────
    # NODE IMPLEMENTATIONS
    # ────────────────────────────────────────────────────────────────────────

    async def _architect_node(self, state: DevguardState) -> dict:
        """
        Architect Agent: Decompose task into security-aware subtasks.

        Returns: {subtasks, architect_reasoning, messages, iteration_count}
        """
        task_desc = state["task_description"]
        iteration = state["iteration_count"]

        # Guard against infinite loops
        if iteration > 5:
            return {
                "messages": ["Max iterations reached"],
                "subtasks": [],
                "architect_reasoning": "Loop guard triggered",
                "iteration_count": iteration + 1,
            }

        # Import and call ArchitectAgent
        from devguard.agents import architect_agent
        output: ArchitectOutput = await architect_agent.decompose(task_desc)

        return {
            "subtasks": output.subtasks,
            "architect_reasoning": output.reasoning,
            "messages": [f"Architect: {output.reasoning}"],
            "iteration_count": iteration + 1,
        }

    async def _coder_node(self, state: DevguardState) -> dict:
        """
        Coder Agent: Generate code for each subtask using PPO-weighted prompts.

        Returns: {code_blocks, coder_rationale, messages, iteration_count}
        """
        iteration = state["iteration_count"]
        subtasks = state["subtasks"]
        policy = state["policy_state"]

        # Import and call CoderAgent
        from devguard.agents import coder_agent

        code_blocks = []
        for subtask in subtasks:
            # Get current learned prompt from policy (placeholder for now)
            prompt = f"Policy v{policy.policy_version}: Generate secure code for {','.join(s.value for s in subtask.security_surfaces)}"
            code: CodeGeneration = await coder_agent.generate(subtask, prompt)
            code_blocks.append(code)

        return {
            "code_blocks": code_blocks,
            "coder_rationale": f"Generated {len(code_blocks)} code blocks using PPO policy v{policy.policy_version}",
            "messages": [f"Coder: generated {len(code_blocks)} code blocks"],
            "iteration_count": iteration + 1,
        }

    async def _auditor_node(self, state: DevguardState) -> dict:
        """
        Auditor Agent: Scan code via Semgrep MCP + RAG similarity search.

        Returns: {audit_findings, remediation_suggestions, reward_signals, messages, iteration_count}
        """
        iteration = state["iteration_count"]
        code_blocks = state["code_blocks"]
        policy = state["policy_state"]

        # Import and call AuditorAgent
        from devguard.agents import auditor_agent

        all_findings = []
        all_remediation = []

        for code_block in code_blocks:
            # Call auditor for each code block
            audit_result: AuditorOutput = await auditor_agent.audit(code_block.code)
            all_findings.extend(audit_result.findings)
            all_remediation.extend(audit_result.remediation_suggestions)

        # Compute reward signal based on findings
        vuln_count = len(all_findings)
        reward = RLRewardSignal(
            vuln_reduction=max(0, 1.0 - vuln_count / 10),
            code_quality=max(0, 100 - vuln_count * 5) / 100,
            security_debt_added=float(vuln_count) / 10,
            total_reward=0.5 + (0.5 if vuln_count == 0 else -0.3 * min(1.0, vuln_count / 5)),
            policy_version=policy.policy_version
        )

        return {
            "audit_findings": all_findings,
            "remediation_suggestions": all_remediation[:3],
            "reward_signals": [reward],
            "messages": [f"Auditor: found {len(all_findings)} issues"],
            "iteration_count": iteration + 1,
        }

    async def _rl_update_node(self, state: DevguardState) -> dict:
        """
        RL Update: Apply PPO policy update based on reward signal.

        Returns: {policy_state, messages, iteration_count}
        """
        iteration = state["iteration_count"]
        reward_signals = state["reward_signals"]

        if not reward_signals:
            return {
                "messages": ["RL: no reward signal, skipping update"],
                "iteration_count": iteration + 1,
            }

        latest_reward = reward_signals[-1]

        # TODO: Call policy_store.ppo_update(old_policy, reward_signal)
        # For now, just increment version
        old_policy = state["policy_state"]
        new_policy = PromptPolicyState(
            policy_version=f"v{int(old_policy.policy_version[1:]) + 1}",
            learned_tokens=old_policy.learned_tokens,
            update_count=old_policy.update_count + 1,
            vuln_improvement_pct=min(100, old_policy.vuln_improvement_pct + latest_reward.vuln_reduction * 10)
        )

        return {
            "policy_state": new_policy,
            "messages": [f"RL: updated policy to {new_policy.policy_version}, reward={latest_reward.total_reward:.2f}"],
            "iteration_count": iteration + 1,
        }

    async def _approval_gate_node(self, state: DevguardState) -> dict:
        """
        Approval Gate: Human review required for critical findings.

        This node can be interrupted via interrupt_before to allow human review.
        Returns: {human_approval_required}
        """
        return {
            "human_approval_required": True,
            "messages": ["Approval: waiting for human review of critical findings"],
        }

    def _route_after_rl(self, state: DevguardState) -> str:
        """
        Conditional routing: if critical findings exist → approval_gate, else → end
        """
        critical_count = sum(
            1 for f in state["audit_findings"]
            if f.severity.value == "critical"
        )
        if critical_count > 0:
            return "approve"
        return "end"

    # ────────────────────────────────────────────────────────────────────────
    # PUBLIC API
    # ────────────────────────────────────────────────────────────────────────

    async def process_task(self, task_description: str, task_id: str = None) -> RiskDecision:
        """
        Execute full DEVGUARD workflow for a single task.

        Args:
            task_description: User's coding task (e.g., "Generate login API")
            task_id: Optional task identifier (auto-generated if not provided)

        Returns:
            RiskDecision with verdict, security score, and audit trail
        """
        if not task_id:
            task_id = f"task-{int(time.time())}"

        # Initialize state
        initial_state: DevguardState = {
            "task_description": task_description,
            "task_id": task_id,
            "subtasks": [],
            "architect_reasoning": "",
            "code_blocks": [],
            "coder_rationale": "",
            "audit_findings": [],
            "remediation_suggestions": [],
            "policy_state": PromptPolicyState(),
            "reward_signals": [],
            "iteration_count": 0,
            "human_approval_required": False,
            "messages": [],
            "tool_calls": [],
            "start_time": time.time(),
            "end_time": None,
        }

        # Run graph
        config = {}
        if self.checkpointer:
            config["configurable"] = {"thread_id": task_id}

        final_state = await self.graph.ainvoke(initial_state, config=config)

        # Construct RiskDecision
        decision = RiskDecision(
            task_id=task_id,
            verdict="WARN" if final_state["audit_findings"] else "APPROVE",
            security_score=100 - (len(final_state["audit_findings"]) * 10),
            reasons=[f.finding for f in final_state["audit_findings"][:3]],
            recommended_fixes=final_state["remediation_suggestions"][:3],
            audit_trail=final_state["messages"],
            total_latency_ms=int((time.time() - final_state["start_time"]) * 1000),
        )

        return decision

    def get_state_history(self, task_id: str) -> List[Dict]:
        """Retrieve full state history for audit trail (requires PostgreSQL checkpointer)."""
        if not self.checkpointer:
            return []

        # TODO: Call self.checkpointer.get_state_history(thread_id=task_id)
        return []


# ══════════════════════════════════════════════════════════════════════════════
# GLOBAL INSTANCE
# ══════════════════════════════════════════════════════════════════════════════

# For now, initialize without PostgreSQL checkpointer (optional later)
# from langgraph.checkpoint.postgres import PostgresSaver
# checkpointer = PostgresSaver.from_conn_string("postgresql://...")
devguard_orchestrator = DevguardOrchestrator(checkpointer=None)
