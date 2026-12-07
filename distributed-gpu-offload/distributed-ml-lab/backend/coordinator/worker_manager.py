import asyncio
import time
import logging
from typing import Dict, Any, List, Optional
from coordinator.config import settings
from coordinator.websocket_manager import ws_manager

logger = logging.getLogger("coordinator.workers")

class WorkerInfo:
    def __init__(self, worker_id: str, hostname: str, ip: str, cpu_cores: int, ram_gb: float, gpu_info: str, writer: asyncio.StreamWriter):
        self.worker_id = worker_id
        self.hostname = hostname
        self.ip = ip
        self.cpu_cores = cpu_cores
        self.ram_gb = ram_gb
        self.gpu_info = gpu_info
        self.writer = writer
        self.status = "ONLINE"  # ONLINE, BUSY, OFFLINE
        self.cpu_percent = 0.0
        self.ram_percent = 0.0
        self.last_heartbeat = time.time()
        self.current_task_id: Optional[str] = None
        self.tasks_completed = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "worker_id": self.worker_id,
            "hostname": self.hostname,
            "ip": self.ip,
            "cpu_cores": self.cpu_cores,
            "ram_gb": round(self.ram_gb, 2),
            "gpu_info": self.gpu_info,
            "status": self.status,
            "cpu_percent": round(self.cpu_percent, 1),
            "ram_percent": round(self.ram_percent, 1),
            "last_heartbeat": round(self.last_heartbeat, 2),
            "current_task_id": self.current_task_id,
            "tasks_completed": self.tasks_completed
        }

class WorkerManager:
    def __init__(self):
        self.workers: Dict[str, WorkerInfo] = {}
        self._monitoring_task: Optional[asyncio.Task] = None
        self.task_manager = None # Set by initialization

    def register_worker(self, worker_id: str, hostname: str, ip: str, cpu_cores: int, ram_gb: float, gpu_info: str, writer: asyncio.StreamWriter) -> WorkerInfo:
        worker = WorkerInfo(worker_id, hostname, ip, cpu_cores, ram_gb, gpu_info, writer)
        self.workers[worker_id] = worker
        logger.info(f"Registered Worker: {worker_id} ({hostname}@{ip}) - Cores: {cpu_cores}, RAM: {ram_gb:.1f}GB")
        
        asyncio.create_task(ws_manager.broadcast({
            "type": "WORKER_REGISTERED",
            "worker": worker.to_dict(),
            "workers": self.get_all_workers()
        }))
        return worker

    def update_heartbeat(self, worker_id: str, cpu_percent: float, ram_percent: float, status: Optional[str] = None):
        if worker_id in self.workers:
            w = self.workers[worker_id]
            w.last_heartbeat = time.time()
            w.cpu_percent = cpu_percent
            w.ram_percent = ram_percent
            if status and w.status != "BUSY":
                w.status = status
            
            asyncio.create_task(ws_manager.broadcast({
                "type": "WORKER_METRICS",
                "worker_id": worker_id,
                "cpu_percent": round(cpu_percent, 1),
                "ram_percent": round(ram_percent, 1),
                "status": w.status
            }))

    def set_worker_status(self, worker_id: str, status: str, task_id: Optional[str] = None):
        if worker_id in self.workers:
            w = self.workers[worker_id]
            w.status = status
            w.current_task_id = task_id
            asyncio.create_task(ws_manager.broadcast({
                "type": "WORKER_STATUS_CHANGED",
                "worker_id": worker_id,
                "status": status,
                "current_task_id": task_id,
                "workers": self.get_all_workers()
            }))

    def get_available_workers(self) -> List[WorkerInfo]:
        return [w for w in self.workers.values() if w.status == "ONLINE"]

    def get_all_workers(self) -> List[Dict[str, Any]]:
        return [w.to_dict() for w in self.workers.values()]

    def get_worker(self, worker_id: str) -> Optional[WorkerInfo]:
        return self.workers.get(worker_id)

    def remove_worker(self, worker_id: str):
        if worker_id in self.workers:
            w = self.workers.pop(worker_id)
            logger.warning(f"Worker disconnected/removed: {worker_id}")
            
            # Notify task manager for fault tolerance task reassignment
            if self.task_manager and w.current_task_id:
                asyncio.create_task(self.task_manager.handle_worker_failure(worker_id, w.current_task_id))
                
            asyncio.create_task(ws_manager.broadcast({
                "type": "WORKER_OFFLINE",
                "worker_id": worker_id,
                "workers": self.get_all_workers()
            }))

    async def start_health_monitor(self):
        logger.info("Starting Worker Health Monitoring Task...")
        while True:
            await asyncio.sleep(settings.HEARTBEAT_INTERVAL)
            now = time.time()
            offline_ids = []
            
            for worker_id, worker in list(self.workers.items()):
                if now - worker.last_heartbeat > settings.HEARTBEAT_TIMEOUT:
                    logger.error(f"Worker {worker_id} missed heartbeat timeout ({settings.HEARTBEAT_TIMEOUT}s). Marking OFFLINE.")
                    worker.status = "OFFLINE"
                    offline_ids.append(worker_id)
            
            for wid in offline_ids:
                self.remove_worker(wid)

worker_manager = WorkerManager()
