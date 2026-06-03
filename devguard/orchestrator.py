from typing import List, Dict, Any
from devguard.types import TaskSpec
from devguard.agents import ArchitectAgent, CoderAgent, AuditorAgent, PPOOptimizerAgent, SAMPLE_TASKS
from devguard.policy_store import policy_store

class DEVGUARDOrchestrator:
    def __init__(self):
        self.architect = ArchitectAgent()
        self.coder = CoderAgent()
        self.auditor = AuditorAgent()
        self.optimizer = PPOOptimizerAgent()
        
    def execute_task(self, task_id: str, epoch: int = 1) -> Dict[str, Any]:
        """Runs the DEVGUARD multi-agent loop for a single coding task specification."""
        task = SAMPLE_TASKS.get(task_id)
        if not task:
            raise ValueError(f"Task {task_id} not found in library")
            
        # 1. Architect decomposition
        nodes = self.architect.decompose_task(task)
        
        artifacts = []
        audits = []
        telemetry_logs = []
        
        # 2. Sequential execution of the DAG nodes
        for node in nodes:
            # Code generation
            code_art = self.coder.generate_code(node, task_id)
            artifacts.append(code_art)
            
            # Audit review
            report = self.auditor.audit_code(code_art)
            audits.append(report)
            
            # PPO gradient optimization step
            telemetry = self.optimizer.optimize_step(
                surface=node.surface,
                report=report,
                epoch=epoch,
                task_id=task_id
            )
            telemetry_logs.append(telemetry)
            
        return {
            "task": task.dict(),
            "dag": [n.dict() for n in nodes],
            "artifacts": [a.dict() for a in artifacts],
            "audits": [au.dict() for au in audits],
            "telemetry": [t.dict() for t in telemetry_logs]
        }
        
    def run_training_session(self, epochs: int = 30) -> Dict[str, Any]:
        """Runs a simulated training session over 30 epochs to converge the prompt-policy."""
        # Reset policy store to cold start conditions (uniform weights)
        policy_store.reset_policies()
        
        history = []
        tasks_pool = list(SAMPLE_TASKS.keys())
        
        for ep in range(1, epochs + 1):
            # Select a task from the pool (sequential or random)
            task_id = tasks_pool[(ep - 1) % len(tasks_pool)]
            result = self.execute_task(task_id, epoch=ep)
            
            # Aggregate metrics across the subtasks of this epoch
            epoch_vulns = sum(len(au["findings"]) for au in result["audits"])
            epoch_quality = sum(au["code_quality_score"] for au in result["audits"]) / len(result["audits"])
            epoch_debt = sum(au["security_debt_score"] for au in result["audits"])
            epoch_reward = sum(t["reward"] for t in result["telemetry"]) / len(result["telemetry"])
            
            # Record policy weights state for tracking
            current_weights = {}
            for surface in policy_store.surfaces:
                current_weights[surface] = policy_store.get_weights(surface)
                
            history.append({
                "epoch": ep,
                "task_id": task_id,
                "vulnerabilities": epoch_vulns,
                "avg_code_quality": round(epoch_quality, 1),
                "total_security_debt": round(epoch_debt, 1),
                "avg_reward": round(epoch_reward, 2),
                "weights": current_weights
            })
            
        return {
            "epochs_run": epochs,
            "history": history
        }

# Global Instance
devguard_orchestrator = DEVGUARDOrchestrator()
