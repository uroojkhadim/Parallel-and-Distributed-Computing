from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import Dict, Any, Optional, List
from coordinator.task_manager import task_manager
from coordinator.tcp_server import tcp_server

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

class BasicDemoRequest(BaseModel):
    num_calculations: int = 100000
    requested_workers: int = 3

class MLTrainRequest(BaseModel):
    title: Optional[str] = "ML Training Job"
    dataset_name: str = "student_performance.csv"
    algorithm: str = "Logistic Regression"
    requested_workers: int = 3
    epochs: int = 10
    train_split: float = 0.80
    target: str = "passed"
    features: List[str] = ["matric_score", "inter_score", "entry_test", "attendance", "study_hours"]
    load_balancing: bool = False

@router.get("")
def list_tasks():
    return {
        "count": len(task_manager.tasks),
        "tasks": task_manager.get_all_tasks()
    }

@router.get("/{task_id}")
def get_task(task_id: str):
    task = task_manager.get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task.to_dict()

@router.post("/basic-demo")
async def start_basic_demo(req: BasicDemoRequest, background_tasks: BackgroundTasks):
    """Level 1 Demo: Sum / Calculation offloading over N numbers across workers."""
    task = task_manager.create_task(
        title=f"Basic Math Demo ({req.num_calculations:,} calcs)",
        task_type="BASIC_CALC",
        dataset_name="N/A",
        algorithm="Square & Sum Reduction",
        params={"num_calculations": req.num_calculations},
        requested_workers=req.requested_workers
    )
    background_tasks.add_task(tcp_server.dispatch_task, task)
    return {"message": "Basic calculation task created", "task": task.to_dict()}

@router.post("/ml-train")
async def start_ml_train(req: MLTrainRequest, background_tasks: BackgroundTasks):
    """Level 2/3 Distributed Machine Learning Training."""
    task = task_manager.create_task(
        title=req.title or f"Distributed {req.algorithm}",
        task_type="ML_TRAIN",
        dataset_name=req.dataset_name,
        algorithm=req.algorithm,
        params={
            "epochs": req.epochs,
            "train_split": req.train_split,
            "target": req.target,
            "features": req.features,
            "load_balancing": req.load_balancing
        },
        requested_workers=req.requested_workers
    )
    background_tasks.add_task(tcp_server.dispatch_task, task)
    return {"message": "ML training task created", "task": task.to_dict()}
