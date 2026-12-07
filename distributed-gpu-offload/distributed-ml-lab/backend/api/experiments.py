import asyncio
import time
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel
from typing import List, Optional
from coordinator.task_manager import task_manager
from coordinator.tcp_server import tcp_server
from coordinator.worker_manager import worker_manager

router = APIRouter(prefix="/api/experiments", tags=["experiments"])

class ComparisonRequest(BaseModel):
    dataset_name: str = "student_performance.csv"
    algorithm: str = "Logistic Regression"
    epochs: int = 5

@router.post("/run-comparison")
async def run_comparison_benchmark(req: ComparisonRequest, background_tasks: BackgroundTasks):
    """
    Runs the exact same training task sequentially using:
    1) 1 Worker
    2) 2 Workers
    3) 3 Workers
    Compares total Execution Time, Speedup, and Efficiency.
    """
    available_workers = len(worker_manager.get_available_workers())
    if available_workers < 1:
        raise HTTPException(status_code=400, detail="At least 1 active worker is required to run benchmarking.")

    # Create task object
    task = task_manager.create_task(
        title=f"Speedup Benchmark ({req.algorithm})",
        task_type="COMPARISON",
        dataset_name=req.dataset_name,
        algorithm=req.algorithm,
        params={
            "epochs": req.epochs,
            "train_split": 0.8,
            "target": "passed",
            "features": ["matric_score", "inter_score", "entry_test", "attendance", "study_hours"]
        },
        requested_workers=min(3, available_workers)
    )

    background_tasks.add_task(execute_benchmark_suite, task, req)
    return {"message": "Benchmark suite started", "task_id": task.task_id}

async def execute_benchmark_suite(task, req):
    """Executes runs for 1 PC, 2 PCs, and 3 PCs sequentially and records metrics."""
    available = worker_manager.get_available_workers()
    max_workers = min(3, len(available))
    
    benchmark_results = []
    baseline_time = 1.0

    for num_w in range(1, max_workers + 1):
        task.log(f"--- Running Benchmark Suite Phase: {num_w} Worker(s) ---")
        
        # Sub-run logic
        start_t = time.time()
        # Simulate / dispatch run on subset of workers
        sub_task = task_manager.create_task(
            title=f"Benchmark Sub-run ({num_w} Workers)",
            task_type="ML_TRAIN",
            dataset_name=req.dataset_name,
            algorithm=req.algorithm,
            params={
                "epochs": req.epochs,
                "train_split": 0.8,
                "target": "passed",
                "features": ["matric_score", "inter_score", "entry_test", "attendance", "study_hours"]
            },
            requested_workers=num_w
        )
        
        await tcp_server.dispatch_task(sub_task)
        
        # Wait for sub_task completion
        while sub_task.status in ["QUEUED", "RUNNING"]:
            await asyncio.sleep(0.5)

        exec_time = max(0.01, sub_task.execution_time)
        if num_w == 1:
            baseline_time = exec_time
            speedup = 1.0
            efficiency = 100.0
        else:
            speedup = baseline_time / exec_time
            efficiency = (speedup / num_w) * 100.0

        benchmark_results.append({
            "workers": num_w,
            "time_sec": round(exec_time, 3),
            "speedup": round(speedup, 2),
            "efficiency": round(efficiency, 1)
        })

    task.status = "COMPLETED"
    task.end_time = time.time()
    task.execution_time = task.end_time - task.start_time
    task.result = {
        "benchmark_table": benchmark_results,
        "baseline_single_pc_time": round(baseline_time, 3)
    }
    task.log("Benchmark Suite Completed Successfully!")
