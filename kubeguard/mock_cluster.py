from typing import Dict, List, Any
from kubeguard.types import NamespaceQuota, PodDetails, KubeEvent, PodStatus

# Mock database simulating on-prem production Kubernetes cluster
MOCK_NAMESPACES = {
    "payment-prod": NamespaceQuota(
        name="payment-prod",
        cpu_limit_cores=8.0,
        cpu_used_cores=7.6,
        mem_limit_gb=32.0,
        mem_used_gb=31.2,
        pods_limit=15,
        pods_used=14,
        status="WARNING"
    ),
    "ledger-prod": NamespaceQuota(
        name="ledger-prod",
        cpu_limit_cores=16.0,
        cpu_used_cores=15.8,
        mem_limit_gb=64.0,
        mem_used_gb=63.9,
        pods_limit=30,
        pods_used=29,
        status="CRITICAL"
    ),
    "auth-prod": NamespaceQuota(
        name="auth-prod",
        cpu_limit_cores=12.0,
        cpu_used_cores=6.0,
        mem_limit_gb=48.0,
        mem_used_gb=24.0,
        pods_limit=20,
        pods_used=10,
        status="CRITICAL"
    ),
    "analytics-prod": NamespaceQuota(
        name="analytics-prod",
        cpu_limit_cores=20.0,
        cpu_used_cores=5.0,
        mem_limit_gb=80.0,
        mem_used_gb=20.0,
        pods_limit=40,
        pods_used=5,
        status="WARNING"
    ),
    "load-test-prod": NamespaceQuota(
        name="load-test-prod",
        cpu_limit_cores=16.0,
        cpu_used_cores=15.6,
        mem_limit_gb=64.0,
        mem_used_gb=40.0,
        pods_limit=20,
        pods_used=8,
        status="WARNING"
    ),
    "batch-prod": NamespaceQuota(
        name="batch-prod",
        cpu_limit_cores=24.0,
        cpu_used_cores=8.0,
        mem_limit_gb=96.0,
        mem_used_gb=32.0,
        pods_limit=30,
        pods_used=5,
        status="CRITICAL"
    ),
    "networking-prod": NamespaceQuota(
        name="networking-prod",
        cpu_limit_cores=8.0,
        cpu_used_cores=2.0,
        mem_limit_gb=32.0,
        mem_used_gb=8.0,
        pods_limit=10,
        pods_used=2,
        status="CRITICAL"
    ),
    "storage-prod": NamespaceQuota(
        name="storage-prod",
        cpu_limit_cores=12.0,
        cpu_used_cores=4.0,
        mem_limit_gb=48.0,
        mem_used_gb=16.0,
        pods_limit=15,
        pods_used=3,
        status="CRITICAL"
    )
}

MOCK_PODS = {
    "payment-prod": [
        PodDetails(
            name="payment-api-67bf859-9xd21",
            status=PodStatus.RUNNING,
            cpu_request="500m",
            cpu_limit="1000m",
            mem_request="2Gi",
            mem_limit="4Gi",
            restarts=0,
            events=[
                KubeEvent(timestamp="10m", event_type="Normal", reason="Scheduled", message="Successfully assigned payment-api to node-3", component="default-scheduler"),
                KubeEvent(timestamp="9m", event_type="Normal", reason="Pulled", message="Container image pulled successfully", component="kubelet")
            ]
        ),
        PodDetails(
            name="payment-worker-89ab12-f72cd",
            status=PodStatus.PENDING,
            cpu_request="1000m",
            cpu_limit="2000m",
            mem_request="4Gi",
            mem_limit="8Gi",
            restarts=0,
            events=[
                KubeEvent(timestamp="2m", event_type="Warning", reason="FailedCreate", message="Error creating pod: pods is forbidden: exceeded quota: payment-quota, requested: cpu=1000m, memory=4Gi, used: cpu=7.6, memory=31.2, limited: cpu=8.0, memory=32.0", component="replicaset-controller")
            ]
        )
    ],
    "ledger-prod": [
        PodDetails(
            name="ledger-db-0",
            status=PodStatus.RUNNING,
            cpu_request="2000m",
            cpu_limit="4000m",
            mem_request="8Gi",
            mem_limit="16Gi",
            restarts=0,
            events=[]
        ),
        PodDetails(
            name="ledger-sync-worker-55cd44-8h221",
            status=PodStatus.OOM_KILLED,
            cpu_request="500m",
            cpu_limit="1000m",
            mem_request="1Gi",
            mem_limit="2Gi",
            restarts=5,
            events=[
                KubeEvent(timestamp="5m", event_type="Warning", reason="BackOff", message="Back-off restarting failed container sync-worker in pod ledger-sync-worker-55cd44-8h221", component="kubelet"),
                KubeEvent(timestamp="12m", event_type="Warning", reason="OOMKilled", message="System OOM killer invoked: container process memory allocation exceeded resource limit (2Gi limit breached)", component="kubelet")
            ]
        )
    ],
    "auth-prod": [
        PodDetails(
            name="auth-portal-df77cb89-x33f2",
            status=PodStatus.CRASH_LOOP,
            cpu_request="250m",
            cpu_limit="500m",
            mem_request="512Mi",
            mem_limit="1Gi",
            restarts=12,
            events=[
                KubeEvent(timestamp="1m", event_type="Warning", reason="FailedMount", message="MountVolume.SetUp failed for volume 'config-vol' : ConfigMap 'auth-config' not found", component="kubelet"),
                KubeEvent(timestamp="8m", event_type="Warning", reason="BackOff", message="Back-off restarting failed container", component="kubelet")
            ]
        )
    ],
    "analytics-prod": [
        PodDetails(
            name="analytics-aggregator-88df79-k92ff",
            status=PodStatus.PENDING,
            cpu_request="4000m",
            cpu_limit="8000m",
            mem_request="16Gi",
            mem_limit="32Gi",
            restarts=0,
            events=[
                KubeEvent(timestamp="4m", event_type="Warning", reason="FailedScheduling", message="0/5 nodes are available: 3 nodes had untolerated taint {node-role.kubernetes.io/master: }, 2 nodes had untolerated taint {dedicated: analytics}. Pod lacks matching tolerations.", component="default-scheduler")
            ]
        )
    ],
    "load-test-prod": [
        PodDetails(
            name="load-generator-68fb4f97-z921c",
            status=PodStatus.RUNNING,
            cpu_request="4000m",
            cpu_limit="4000m",
            mem_request="8Gi",
            mem_limit="8Gi",
            restarts=0,
            events=[
                KubeEvent(timestamp="3m", event_type="Warning", reason="CPUThrottlingHigh", message="CPU limit reached (4000m). Container processes are heavily throttled. Latency spikes detected during load tests.", component="kubelet")
            ]
        )
    ],
    "batch-prod": [
        PodDetails(
            name="consolidator-job-xx982",
            status=PodStatus.PENDING,
            cpu_request="2000m",
            cpu_limit="4000m",
            mem_request="4Gi",
            mem_limit="8Gi",
            restarts=0,
            events=[
                KubeEvent(timestamp="6m", event_type="Warning", reason="DeadlineExceeded", message="Job consolidator-job exceeded active deadline limit of 1800 seconds. Executing process was terminated by controller.", component="job-controller")
            ]
        )
    ],
    "networking-prod": [
        PodDetails(
            name="api-gateway-77b5f9-w32cc",
            status=PodStatus.RUNNING,
            cpu_request="500m",
            cpu_limit="1000m",
            mem_request="1Gi",
            mem_limit="2Gi",
            restarts=0,
            events=[
                KubeEvent(timestamp="1m", event_type="Warning", reason="NoEndpoints", message="Service 'api-gateway-service' has 0 active endpoints. Selector label mismatch: service queries app=api-gw, but pod is labeled app=api-gateway.", component="service-controller")
            ]
        )
    ],
    "storage-prod": [
        PodDetails(
            name="ledger-db-replica-0",
            status=PodStatus.PENDING,
            cpu_request="1000m",
            cpu_limit="2000m",
            mem_request="4Gi",
            mem_limit="8Gi",
            restarts=0,
            events=[
                KubeEvent(timestamp="2m", event_type="Warning", reason="VolumeBindingFailed", message="pod has unbound PersistentVolumeClaims: ledger-pvc. StorageClass 'manual' does not support dynamic volume provisioning.", component="volume-binder")
            ]
        )
    ]
}
