import random
from typing import List, Dict, Any, Optional, Tuple
from kubeguard.types import NamespaceQuota, PodDetails, KubeEvent, PodStatus, RemediationAction, DiagnosticReport
from kubeguard.mock_cluster import MOCK_NAMESPACES, MOCK_PODS

class ClusterScannerAgent:
    """Agent 1: Scans namespace resource quotas and pod state allocations."""
    def scan_resource_state(self, namespace: str) -> Tuple[Optional[NamespaceQuota], List[PodDetails], List[str]]:
        logs = []
        ns = MOCK_NAMESPACES.get(namespace)
        pods = MOCK_PODS.get(namespace, [])
        
        if not ns:
            logs.append(f"Scanner: Namespace '{namespace}' not found.")
            return None, [], logs
            
        logs.append(f"Scanner: Scanned namespace '{namespace}'. Quota usage: CPU={ns.cpu_used_cores}/{ns.cpu_limit_cores} cores | Mem={ns.mem_used_gb}/{ns.mem_limit_gb} GB.")
        logs.append(f"Scanner: Discovered {len(pods)} pod allocations.")
        
        for pod in pods:
            logs.append(f"Scanner: Pod '{pod.name}' status is '{pod.status.value}' with {pod.restarts} restarts.")
            
        return ns, pods, logs


class KubeEventAgent:
    """Agent 2: Scans Kubernetes event streams to extract warning causes."""
    def analyze_events(self, pods: List[PodDetails]) -> Tuple[Optional[KubeEvent], Optional[str], List[str]]:
        logs = []
        critical_event = None
        detected_cause = None
        
        for pod in pods:
            logs.append(f"EventAgent: Analyzing pod '{pod.name}' event backlog...")
            for ev in pod.events:
                if ev.event_type == "Warning":
                    logs.append(f"EventAgent: Found Warning event [{ev.reason}]: {ev.message}")
                    critical_event = ev
                    
                    # Root cause heuristic
                    if ev.reason == "FailedCreate" and "quota" in ev.message.lower():
                        detected_cause = "CPU_QUOTA_EXCEEDED"
                    elif ev.reason == "OOMKilled" or "oom" in ev.message.lower():
                        detected_cause = "MEMORY_OOM_KILLED"
                    elif ev.reason == "FailedMount" and "configmap" in ev.message.lower():
                        detected_cause = "MISSING_CONFIGMAP_DEPENDENCY"
                    elif ev.reason == "FailedScheduling" and "taint" in ev.message.lower():
                        detected_cause = "SCHEDULING_TAINT_MISMATCH"
                    elif ev.reason == "CPUThrottlingHigh" or "throttled" in ev.message.lower():
                        detected_cause = "LOAD_TEST_THROTTLED"
                    elif ev.reason == "DeadlineExceeded" or "deadline" in ev.message.lower():
                        detected_cause = "JOB_TRIGGER_FAILED"
                    elif ev.reason == "NoEndpoints" or "selector" in ev.message.lower():
                        detected_cause = "SERVICE_SELECTOR_MISMATCH"
                    elif ev.reason == "VolumeBindingFailed" or "unbound" in ev.message.lower():
                        detected_cause = "PVC_BINDING_FAILURE"
                        
            if detected_cause:
                logs.append(f"EventAgent: Diagnosed root cause as: '{detected_cause}'")
                break
                
        return critical_event, detected_cause, logs


class RemediationAgent:
    """Agent 3: Proposes policy-compliant self-service YAML patches and scripts."""
    def suggest_fix(self, cause: str, namespace: str) -> Tuple[Optional[RemediationAction], List[str]]:
        logs = []
        action = None
        
        if cause == "CPU_QUOTA_EXCEEDED":
            action = RemediationAction(
                action_id="rem-quota-increase",
                title="Request Temporary Namespace CPU Quota Increase",
                description="Elevate CPU limits from 8.0 to 12.0 cores for 4 hours to accommodate payment-worker replica load.",
                remediation_type="TEMPORARY_QUOTA_INCREASE",
                yaml_patch=(
                    "apiVersion: v1\n"
                    "kind: ResourceQuota\n"
                    "metadata:\n"
                    "  name: payment-quota\n"
                    "  namespace: payment-prod\n"
                    "spec:\n"
                    "  hard:\n"
                    "    cpu: '12'\n"
                    "    memory: 48Gi"
                ),
                safe_to_apply=True,
                requires_approval=True
            )
            logs.append("RemediationAgent: Formulated temporary ResourceQuota expansion patch.")
            
        elif cause == "MEMORY_OOM_KILLED":
            action = RemediationAction(
                action_id="rem-oom-patch",
                title="Increase Pod Memory limits to 4Gi",
                description="Double the pod allocation memory resources in deployment specs to mitigate worker memory leak.",
                remediation_type="RESCALE_RESOURCES",
                yaml_patch=(
                    "apiVersion: apps/v1\n"
                    "kind: Deployment\n"
                    "metadata:\n"
                    "  name: ledger-sync-worker\n"
                    "spec:\n"
                    "  template:\n"
                    "    spec:\n"
                    "      containers:\n"
                    "      - name: sync-worker\n"
                    "        resources:\n"
                    "          requests:\n"
                    "            memory: 2Gi\n"
                    "          limits:\n"
                    "            memory: 4Gi"
                ),
                safe_to_apply=True,
                requires_approval=False
            )
            logs.append("RemediationAgent: Drafted memory specification upgrade patch.")
            
        elif cause == "MISSING_CONFIGMAP_DEPENDENCY":
            action = RemediationAction(
                action_id="rem-create-configmap",
                title="Instantiate Missing ConfigMap dependency",
                description="Publish baseline configuration settings configmap 'auth-config' to enable pod mount phase.",
                remediation_type="CLEANUP_SECRETS",
                yaml_patch=(
                    "apiVersion: v1\n"
                    "kind: ConfigMap\n"
                    "metadata:\n"
                    "  name: auth-config\n"
                    "  namespace: auth-prod\n"
                    "data:\n"
                    "  AUTH_PORTAL_ENV: 'prod'\n"
                    "  SESSION_TIMEOUT: '3600'"
                ),
                safe_to_apply=True,
                requires_approval=False
            )
            logs.append("RemediationAgent: Created placeholder ConfigMap deployment blueprint.")
            
        elif cause == "SCHEDULING_TAINT_MISMATCH":
            action = RemediationAction(
                action_id="rem-add-toleration",
                title="Apply Node Tolerations to Analytics Deployment",
                description="Add tolerations for 'dedicated=analytics:NoSchedule' to scheduled pod template specifications.",
                remediation_type="RESCALE_RESOURCES",
                yaml_patch=(
                    "apiVersion: apps/v1\n"
                    "kind: Deployment\n"
                    "metadata:\n"
                    "  name: analytics-aggregator\n"
                    "spec:\n"
                    "  template:\n"
                    "    spec:\n"
                    "      tolerations:\n"
                    "      - key: 'dedicated'\n"
                    "        operator: 'Equal'\n"
                    "        value: 'analytics'\n"
                    "        effect: 'NoSchedule'"
                ),
                safe_to_apply=True,
                requires_approval=False
            )
            logs.append("RemediationAgent: Added analytics dedicated pool node tolerations.")
            
        elif cause == "LOAD_TEST_THROTTLED":
            action = RemediationAction(
                action_id="rem-loadtest-scale",
                title="Configure Horizontal Pod Autoscaling (HPA)",
                description="Deploy HPA spec with scaling target of 70% CPU threshold and limit scale cap at 10 replicas.",
                remediation_type="RESCALE_RESOURCES",
                yaml_patch=(
                    "apiVersion: autoscaling/v2\n"
                    "kind: HorizontalPodAutoscaler\n"
                    "metadata:\n"
                    "  name: load-generator-hpa\n"
                    "  namespace: load-test-prod\n"
                    "spec:\n"
                    "  maxReplicas: 10\n"
                    "  minReplicas: 2\n"
                    "  metrics:\n"
                    "  - type: Resource\n"
                    "    resource:\n"
                    "      name: cpu\n"
                    "      target:\n"
                    "        type: Utilization\n"
                    "        averageUtilization: 70"
                ),
                safe_to_apply=True,
                requires_approval=False
            )
            logs.append("RemediationAgent: Drafted HPA auto-scaling profile.")
            
        elif cause == "JOB_TRIGGER_FAILED":
            action = RemediationAction(
                action_id="rem-job-restart",
                title="Extend Job Active Deadline & Re-trigger",
                description="Extend Job activeDeadlineSeconds to 3600s in batch spec to accommodate massive data size consolidation.",
                remediation_type="TEMPORARY_QUOTA_INCREASE",
                yaml_patch=(
                    "apiVersion: batch/v1\n"
                    "kind: Job\n"
                    "metadata:\n"
                    "  name: consolidator-job\n"
                    "  namespace: batch-prod\n"
                    "spec:\n"
                    "  activeDeadlineSeconds: 3600\n"
                    "  backoffLimit: 4\n"
                    "  template:\n"
                    "    spec:\n"
                    "      restartPolicy: OnFailure"
                ),
                safe_to_apply=True,
                requires_approval=False
            )
            logs.append("RemediationAgent: Extended batch consolidation job run timeout limit.")
            
        elif cause == "SERVICE_SELECTOR_MISMATCH":
            action = RemediationAction(
                action_id="rem-service-selector",
                title="Correct Service Label Selector Mappings",
                description="Update the Service selector specifications from app=api-gw to app=api-gateway to match gateway pod labels.",
                remediation_type="RESCALE_RESOURCES",
                yaml_patch=(
                    "apiVersion: v1\n"
                    "kind: Service\n"
                    "metadata:\n"
                    "  name: api-gateway-service\n"
                    "  namespace: networking-prod\n"
                    "spec:\n"
                    "  selector:\n"
                    "    app: api-gateway\n"
                    "  ports:\n"
                    "  - port: 80\n"
                    "    targetPort: 8080"
                ),
                safe_to_apply=True,
                requires_approval=False
            )
            logs.append("RemediationAgent: Fixed service target label selector mismatch.")
            
        elif cause == "PVC_BINDING_FAILURE":
            action = RemediationAction(
                action_id="rem-pvc-bind",
                title="Migrate PVC Storage Class to Dynamic Provisioner",
                description="Update PersistentVolumeClaim to utilize the cluster dynamic storage class provisioner (gp2-dynamic).",
                remediation_type="TEMPORARY_QUOTA_INCREASE",
                yaml_patch=(
                    "apiVersion: v1\n"
                    "kind: PersistentVolumeClaim\n"
                    "metadata:\n"
                    "  name: ledger-pvc\n"
                    "  namespace: storage-prod\n"
                    "spec:\n"
                    "  accessModes:\n"
                    "    - ReadWriteOnce\n"
                    "  storageClassName: gp2-dynamic\n"
                    "  resources:\n"
                    "    requests:\n"
                    "      storage: 20Gi"
                ),
                safe_to_apply=True,
                requires_approval=False
            )
            logs.append("RemediationAgent: Swapped static storageClass for dynamic storage binder.")
            
        else:
            logs.append("RemediationAgent: No custom fix available for current condition.")
            
        return action, logs


class PolicyGatekeeperAgent:
    """Agent 4: Reviews remediation suggestions against restricted JPMC Policies."""
    def audit_remediation(self, action: Optional[RemediationAction], namespace: str) -> Tuple[bool, List[str]]:
        logs = []
        if not action:
            return True, logs
            
        logs.append(f"Gatekeeper: Auditing remediation plan '{action.action_id}' for namespace '{namespace}'...")
        
        # Policy Rule 1: No privileged pod runs
        if "privileged: true" in action.yaml_patch:
            logs.append("Gatekeeper: [REJECT] Remediation attempts to establish privileged container runtime namespaces.")
            return False, logs
            
        # Policy Rule 2: Resource limit ceiling caps
        if "memory: 64Gi" in action.yaml_patch:
            logs.append("Gatekeeper: [REJECT] Memory limit change exceeds the standard maximum ceiling proxy (32Gi).")
            return False, logs
            
        # Policy Rule 3: Autoscale replica cap
        if action.action_id == "rem-loadtest-scale" and "maxReplicas: 10" in action.yaml_patch:
            logs.append("Gatekeeper: [PASS] Autoscale cap (10) complies with maximum load-test pod density guidelines.")
            
        # Policy Rule 4: Quota request cap
        if action.remediation_type == "TEMPORARY_QUOTA_INCREASE" and namespace == "payment-prod":
            logs.append("Gatekeeper: [WARN] Temporary quota request requires designated Line of Business (CIB) Lead approval.")
            logs.append("Gatekeeper: [PASS] Config checks succeed. Queued for developer self-service execution upon approval.")
            return True, logs
            
        logs.append("Gatekeeper: [PASS] Remediation complies with SDLC production security policy controls.")
        return True, logs
