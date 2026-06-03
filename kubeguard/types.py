from enum import Enum
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

class PodStatus(str, Enum):
    RUNNING = "Running"
    PENDING = "Pending"
    CRASH_LOOP = "CrashLoopBackOff"
    OOM_KILLED = "OOMKilled"
    FAILED_SCHEDULING = "FailedScheduling"
    EVICTED = "Evicted"

class KubeEvent(BaseModel):
    timestamp: str
    event_type: str
    reason: str
    message: str
    component: str

class PodDetails(BaseModel):
    name: str
    status: PodStatus
    cpu_request: str
    cpu_limit: str
    mem_request: str
    mem_limit: str
    restarts: int
    events: List[KubeEvent]

class NamespaceQuota(BaseModel):
    name: str
    cpu_limit_cores: float
    cpu_used_cores: float
    mem_limit_gb: float
    mem_used_gb: float
    pods_limit: int
    pods_used: int
    status: str  # "HEALTHY", "WARNING", "CRITICAL"

class RemediationAction(BaseModel):
    action_id: str
    title: str
    description: str
    remediation_type: str  # "RESCALE_RESOURCES", "TEMPORARY_QUOTA_INCREASE", "EVICT_COMPLETED_PODS", "CLEANUP_SECRETS"
    yaml_patch: str
    safe_to_apply: bool
    requires_approval: bool

class DiagnosticReport(BaseModel):
    namespace: str
    target_pod: Optional[str]
    verdict: str  # "OK", "RESOURCE_EXHAUSTED", "SCHEDULING_BLOCKED", "PROCESS_CRASHED"
    criticality: str  # "LOW", "MEDIUM", "HIGH", "CRITICAL"
    reasoning: str
    agent_logs: List[str]
    suggested_remediation: Optional[RemediationAction]
