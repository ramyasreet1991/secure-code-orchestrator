from typing import List, Dict, Any, Optional
from kubeguard.types import DiagnosticReport, RemediationAction, PodStatus
from kubeguard.agents import ClusterScannerAgent, KubeEventAgent, RemediationAgent, PolicyGatekeeperAgent
from kubeguard.mock_cluster import MOCK_NAMESPACES, MOCK_PODS

class KubeGuardOrchestrator:
    """The coordinator agent that runs diagnostics and triggers in-memory fixes."""
    def __init__(self):
        self.scanner = ClusterScannerAgent()
        self.event_analyzer = KubeEventAgent()
        self.remediator = RemediationAgent()
        self.gatekeeper = PolicyGatekeeperAgent()
        
    async def run_diagnostics(self, namespace: str) -> DiagnosticReport:
        agent_logs = []
        agent_logs.append("Orchestrator: Initializing KUBEGUARD multi-agent diagnostic runbook...")
        
        # 1. Scan resource state
        ns_quota, pods, scan_logs = self.scanner.scan_resource_state(namespace)
        agent_logs.extend(scan_logs)
        
        if not ns_quota:
            return DiagnosticReport(
                namespace=namespace,
                target_pod=None,
                verdict="UNKNOWN_NAMESPACE",
                criticality="LOW",
                reasoning="Specified namespace does not exist.",
                agent_logs=agent_logs,
                suggested_remediation=None
            )
            
        # 2. Analyze warning events
        critical_event, cause, event_logs = self.event_analyzer.analyze_events(pods)
        agent_logs.extend(event_logs)
        
        if not cause:
            agent_logs.append("Orchestrator: All pods are running normally. No warnings found.")
            return DiagnosticReport(
                namespace=namespace,
                target_pod=None,
                verdict="OK",
                criticality="LOW",
                reasoning="Namespace is running within specified operational parameters.",
                agent_logs=agent_logs,
                suggested_remediation=None
            )
            
        # 3. Formulate remediation proposal
        remediation, rem_logs = self.remediator.suggest_fix(cause, namespace)
        agent_logs.extend(rem_logs)
        
        # 4. Review policy controls
        passed, gate_logs = self.gatekeeper.audit_remediation(remediation, namespace)
        agent_logs.extend(gate_logs)
        
        # Setup verdicts
        target_pod = next((p.name for p in pods if p.status != PodStatus.RUNNING), None)
        if not target_pod and pods:
            # For running pods with warnings, target the first pod
            target_pod = pods[0].name
            
        verdict_map = {
            "CPU_QUOTA_EXCEEDED": "RESOURCE_EXHAUSTED",
            "MEMORY_OOM_KILLED": "RESOURCE_EXHAUSTED",
            "MISSING_CONFIGMAP_DEPENDENCY": "PROCESS_CRASHED",
            "SCHEDULING_TAINT_MISMATCH": "SCHEDULING_BLOCKED",
            "LOAD_TEST_THROTTLED": "RESOURCE_EXHAUSTED",
            "JOB_TRIGGER_FAILED": "PROCESS_CRASHED",
            "SERVICE_SELECTOR_MISMATCH": "SCHEDULING_BLOCKED",
            "PVC_BINDING_FAILURE": "SCHEDULING_BLOCKED"
        }
        
        criticality_map = {
            "CPU_QUOTA_EXCEEDED": "HIGH",
            "MEMORY_OOM_KILLED": "CRITICAL",
            "MISSING_CONFIGMAP_DEPENDENCY": "CRITICAL",
            "SCHEDULING_TAINT_MISMATCH": "MEDIUM",
            "LOAD_TEST_THROTTLED": "HIGH",
            "JOB_TRIGGER_FAILED": "HIGH",
            "SERVICE_SELECTOR_MISMATCH": "HIGH",
            "PVC_BINDING_FAILURE": "CRITICAL"
        }
        
        reasoning_map = {
            "RESOURCE_EXHAUSTED": f"Namespace resources are saturated or throttled. Target pod '{target_pod}' has hit CPU limits or memory limit bounds.",
            "PROCESS_CRASHED": f"Target pod/job '{target_pod}' has failed execution or lacks critical ConfigMap dependencies.",
            "SCHEDULING_BLOCKED": f"Target pod/service '{target_pod}' is blocked due to node affinity, volume bindings, or invalid selector labels."
        }
        
        verdict = verdict_map.get(cause, "UNKNOWN_ERROR")
        criticality = criticality_map.get(cause, "LOW")
        reasoning = reasoning_map.get(verdict, "System diagnostics completed with unresolved warnings.")
        
        # If policy check failed, clear remediation suggested
        if not passed:
            remediation = None
            reasoning += " Note: Proposed fixes failed JPMC SDLC security audit compliance checks."
            
        return DiagnosticReport(
            namespace=namespace,
            target_pod=target_pod,
            verdict=verdict,
            criticality=criticality,
            reasoning=reasoning,
            agent_logs=agent_logs,
            suggested_remediation=remediation
        )
        
    def apply_remediation(self, namespace: str, action_id: str) -> Dict[str, Any]:
        """Mutate mock cluster in-memory state to simulate resolving the issues."""
        ns = MOCK_NAMESPACES.get(namespace)
        pods = MOCK_PODS.get(namespace, [])
        
        if not ns:
            return {"success": False, "message": "Namespace not found"}
            
        if namespace == "payment-prod" and action_id == "rem-quota-increase":
            ns.cpu_limit_cores = 12.0
            ns.mem_limit_gb = 48.0
            ns.status = "HEALTHY"
            for p in pods:
                if p.status == PodStatus.PENDING:
                    p.status = PodStatus.RUNNING
                    p.events = []
            return {"success": True, "message": "Namespace CPU/Memory quota expanded successfully. payment-worker pod is now Scheduled and Running."}
            
        elif namespace == "ledger-prod" and action_id == "rem-oom-patch":
            for p in pods:
                if p.status == PodStatus.OOM_KILLED:
                    p.status = PodStatus.RUNNING
                    p.restarts = 0
                    p.mem_limit = "4Gi"
                    p.events = []
            ns.status = "HEALTHY"
            return {"success": True, "message": "Pod memory specifications scaled to 4Gi. ledger-sync-worker is stable and running."}
            
        elif namespace == "auth-prod" and action_id == "rem-create-configmap":
            for p in pods:
                if p.status == PodStatus.CRASH_LOOP:
                    p.status = PodStatus.RUNNING
                    p.restarts = 0
                    p.events = []
            ns.status = "HEALTHY"
            return {"success": True, "message": "ConfigMap 'auth-config' successfully generated. auth-portal pod mounts succeeded."}
            
        elif namespace == "analytics-prod" and action_id == "rem-add-toleration":
            for p in pods:
                if p.status == PodStatus.PENDING:
                    p.status = PodStatus.RUNNING
                    p.events = []
            ns.status = "HEALTHY"
            return {"success": True, "message": "Toleration parameters injected into analytics-aggregator pod template. Pod scheduled successfully."}
            
        elif namespace == "load-test-prod" and action_id == "rem-loadtest-scale":
            for p in pods:
                if p.name.startswith("load-generator"):
                    p.cpu_limit = "8000m"
                    p.events = []
            ns.status = "HEALTHY"
            return {"success": True, "message": "HPA autoscaler template established. Max replicas set to 10. Load test pod throttling resolved."}
            
        elif namespace == "batch-prod" and action_id == "rem-job-restart":
            for p in pods:
                if p.name.startswith("consolidator-job"):
                    p.status = PodStatus.RUNNING
                    p.events = []
            ns.status = "HEALTHY"
            return {"success": True, "message": "Batch consolidation job deadline extended to 3600 seconds. Job execution triggered and running."}
            
        elif namespace == "networking-prod" and action_id == "rem-service-selector":
            for p in pods:
                if p.name.startswith("api-gateway"):
                    p.events = []
            ns.status = "HEALTHY"
            return {"success": True, "message": "Service target labels updated to app=api-gateway. Traffic endpoint successfully mapped."}
            
        elif namespace == "storage-prod" and action_id == "rem-pvc-bind":
            for p in pods:
                if p.name.startswith("ledger-db-replica"):
                    p.status = PodStatus.RUNNING
                    p.events = []
            ns.status = "HEALTHY"
            return {"success": True, "message": "Ledger PersistentVolumeClaim updated to use gp2-dynamic provisioner. Dynamic bind completed successfully."}
            
        return {"success": False, "message": "Remediation action ID not recognized for selected namespace context."}

# Global Instance
kubeguard_orchestrator = KubeGuardOrchestrator()
