from fastapi import APIRouter, HTTPException
from coordinator.worker_manager import worker_manager

router = APIRouter(prefix="/api/workers", tags=["workers"])

@router.get("")
def list_workers():
    """Returns all registered worker nodes and their real-time telemetry."""
    return {
        "count": len(worker_manager.workers),
        "online_count": len(worker_manager.get_available_workers()),
        "workers": worker_manager.get_all_workers()
    }

@router.get("/{worker_id}")
def get_worker(worker_id: str):
    """Returns specific worker information."""
    w = worker_manager.get_worker(worker_id)
    if not w:
        raise HTTPException(status_code=404, detail="Worker not found")
    return w.to_dict()
