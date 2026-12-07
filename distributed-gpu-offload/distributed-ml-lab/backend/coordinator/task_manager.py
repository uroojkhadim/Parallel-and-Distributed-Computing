import asyncio
import time
import logging
import uuid
from typing import Dict, Any, List, Optional
from coordinator.worker_manager import worker_manager
from coordinator.scheduler import TaskScheduler
from coordinator.aggregator import Aggregator
from coordinator.websocket_manager import ws_manager

logger = logging.getLogger("coordinator.task_manager")

class Task:
    def __init__(self, task_id: str, title: str, task_type: str, dataset_name: str, algorithm: str, params: Dict[str, Any], requested_workers: int):
        self.task_id = task_id
        self.title = title
        self.task_type = task_type  # 'BASIC_CALC', 'ML_TRAIN', 'COMPARISON'
        self.dataset_name = dataset_name
        self.algorithm = algorithm
        self.params = params
        self.requested_workers = requested_workers
        self.status = "QUEUED"  # QUEUED, RUNNING, COMPLETED, FAILED
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None
        self.execution_time: float = 0.0
        self.sequential_time: Optional[float] = None
        self.speedup: float = 1.0
        self.efficiency: float = 100.0
        self.worker_assignments: List[Dict[str, Any]] = []
        self.worker_progress: Dict[str, float] = {}
        self.sub_results: Dict[str, Any] = {}
        self.result: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
        self.logs: List[str] = []

    def log(self, message: str):
        timestamp = time.strftime("[%H:%M:%S]")
        formatted_log = f"{timestamp} {message}"
        self.logs.append(formatted_log)
        logger.info(f"[{self.task_id}] {message}")
        asyncio.create_task(ws_manager.broadcast({
            "type": "TASK_LOG",
            "task_id": self.task_id,
            "log": formatted_log
        }))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_id": self.task_id,
            "title": self.title,
            "task_type": self.task_type,
            "dataset_name": self.dataset_name,
            "algorithm": self.algorithm,
            "params": self.params,
            "requested_workers": self.requested_workers,
            "status": self.status,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "execution_time": round(self.execution_time, 3),
            "sequential_time": round(self.sequential_time, 3) if self.sequential_time else None,
            "speedup": round(self.speedup, 2),
            "efficiency": round(self.efficiency, 1),
            "worker_assignments": self.worker_assignments,
            "worker_progress": self.worker_progress,
            "result": self.result,
            "error": self.error,
            "logs": self.logs
        }

class TaskManager:
    def __init__(self):
        self.tasks: Dict[str, Task] = {}
        self.tcp_server = None # Set by initialization

    def create_task(self, title: str, task_type: str, dataset_name: str, algorithm: str, params: Dict[str, Any], requested_workers: int) -> Task:
        task_id = f"TASK-{uuid.uuid4().hex[:8].upper()}"
        task = Task(task_id, title, task_type, dataset_name, algorithm, params, requested_workers)
        self.tasks[task_id] = task
        task.log(f"Created task '{title}' ({task_type}) - Algorithm: {algorithm}, Requested Workers: {requested_workers}")
        
        asyncio.create_task(ws_manager.broadcast({
            "type": "TASK_CREATED",
            "task": task.to_dict(),
            "tasks": self.get_all_tasks()
        }))
        return task

    def get_task(self, task_id: str) -> Optional[Task]:
        return self.tasks.get(task_id)

    def get_all_tasks(self) -> List[Dict[str, Any]]:
        return [t.to_dict() for t in self.tasks.values()]

    def update_worker_progress(self, task_id: str, worker_id: str, progress: float):
        if task_id in self.tasks:
            task = self.tasks[task_id]
            task.worker_progress[worker_id] = round(progress, 1)
            
            asyncio.create_task(ws_manager.broadcast({
                "type": "TASK_PROGRESS",
                "task_id": task_id,
                "worker_id": worker_id,
                "progress": round(progress, 1),
                "overall_progress": round(sum(task.worker_progress.values()) / max(1, len(task.worker_assignments)), 1)
            }))

    def record_sub_result(self, task_id: str, worker_id: str, sub_result: Dict[str, Any]):
        if task_id in self.tasks:
            task = self.tasks[task_id]
            task.sub_results[worker_id] = sub_result
            task.log(f"Received result chunk from worker {worker_id}")

    async def handle_worker_failure(self, failed_worker_id: str, active_task_id: str):
        """Fault Tolerance handler: reassign unfinished sub-task to remaining healthy workers."""
        if active_task_id not in self.tasks:
            return
            
        task = self.tasks[active_task_id]
        if task.status != "RUNNING":
            return

        task.log(f"⚠️ FAULT TOLERANCE ALERT: Worker {failed_worker_id} disconnected during task execution!")
        available = worker_manager.get_available_workers()
        
        if not available:
            task.status = "FAILED"
            task.error = f"Worker {failed_worker_id} failed and no remaining healthy workers are available."
            task.log(f"Task failed: No remaining workers.")
            await ws_manager.broadcast({"type": "TASK_FAILED", "task_id": active_task_id, "error": task.error})
            return

        target_worker = available[0]
        task.log(f"Reassigning work from failed worker {failed_worker_id} -> {target_worker.worker_id}")
        
        # Update assignment list
        for assign in task.worker_assignments:
            if assign.get("worker_id") == failed_worker_id:
                assign["worker_id"] = target_worker.worker_id
                assign["reassigned"] = True
                
        # Trigger tcp server dispatch to new target worker
        if self.tcp_server:
            await self.tcp_server.reassign_subtask(target_worker.worker_id, task, failed_worker_id)

task_manager = TaskManager()
worker_manager.task_manager = task_manager
