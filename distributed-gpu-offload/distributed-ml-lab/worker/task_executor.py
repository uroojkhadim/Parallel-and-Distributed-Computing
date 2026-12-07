import numpy as np
import multiprocessing as mp
import logging
from typing import Dict, Any
from ml_engine import LocalMLEngine

logger = logging.getLogger("worker.executor")

def _parallel_basic_chunk(args):
    start, end = args
    return LocalMLEngine.compute_basic_range(start, end)

class TaskExecutor:
    def __init__(self):
        self.num_cores = mp.cpu_count()

    def execute_basic_calc(self, start: int, end: int) -> Dict[str, Any]:
        """Utilize Python Multiprocessing Pool to distribute sub-ranges over local CPU cores."""
        total = end - start + 1
        if total <= 10000 or self.num_cores <= 1:
            return LocalMLEngine.compute_basic_range(start, end)

        # Divide into core chunks
        step = total // self.num_cores
        tasks = []
        curr = start
        for i in range(self.num_cores):
            sub_end = min(curr + step - 1, end)
            if i == self.num_cores - 1:
                sub_end = end
            if curr <= end:
                tasks.append((curr, sub_end))
                curr = sub_end + 1

        logger.info(f"Splitting range [{start}..{end}] into {len(tasks)} parallel core tasks.")
        with mp.Pool(processes=len(tasks)) as pool:
            results = pool.map(_parallel_basic_chunk, tasks)

        # Sum up core results
        t_sum = sum(r["sum"] for r in results)
        t_count = sum(r["count"] for r in results)
        t_sq = sum(r["squared_sum"] for r in results)
        max_time = max(r["compute_time"] for r in results)

        return {
            "sum": t_sum,
            "count": t_count,
            "squared_sum": t_sq,
            "compute_time": max_time,
            "cores_used": len(tasks)
        }

    def execute_ml_task(self, algorithm: str, X_chunk: np.ndarray, y_chunk: np.ndarray, model_params: Dict[str, Any]) -> Dict[str, Any]:
        algo = algorithm.lower().replace(" ", "_")
        
        if algo == "logistic_regression":
            return LocalMLEngine.train_logistic_step(X_chunk, y_chunk, model_params)
        elif algo == "linear_regression":
            return LocalMLEngine.train_linear_step(X_chunk, y_chunk, model_params)
        elif algo == "decision_tree":
            return LocalMLEngine.train_decision_tree_chunk(X_chunk, y_chunk)
        elif algo == "random_forest":
            return LocalMLEngine.train_random_forest_chunk(X_chunk, y_chunk)
        elif algo in ["kmeans", "k-means"]:
            k = model_params.get("k", 3)
            centroids = np.array(model_params.get("centroids", X_chunk[:k]))
            return LocalMLEngine.train_kmeans_step(X_chunk, centroids)
        else:
            # Fallback default to logistic step
            return LocalMLEngine.train_logistic_step(X_chunk, y_chunk, model_params)
