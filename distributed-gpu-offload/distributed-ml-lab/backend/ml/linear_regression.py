import numpy as np
from typing import List, Dict, Any, Tuple
from ml.base import BaseDistributedML
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error

class DistributedLinearRegression(BaseDistributedML):
    def prepare_chunks(self, X: np.ndarray, y: np.ndarray, num_workers: int) -> List[Tuple[np.ndarray, np.ndarray]]:
        n_samples = len(X)
        chunk_size = int(np.ceil(n_samples / num_workers))
        chunks = []
        for i in range(num_workers):
            start = i * chunk_size
            end = min(start + chunk_size, n_samples)
            if start < n_samples:
                chunks.append((X[start:end], y[start:end]))
        return chunks

    def aggregate_iteration(self, worker_results: List[Dict[str, Any]], sample_counts: List[int]) -> Dict[str, Any]:
        total_samples = sum(sample_counts)
        if total_samples == 0 or not worker_results:
            return {}

        first_weights = np.array(worker_results[0]["weights"])
        aggregated_weights = np.zeros_like(first_weights, dtype=float)
        aggregated_bias = 0.0
        total_loss = 0.0

        for i, res in enumerate(worker_results):
            w = np.array(res["weights"])
            b = float(res.get("bias", 0.0))
            loss = float(res.get("loss", 0.0))
            
            weight_factor = sample_counts[i] / total_samples
            aggregated_weights += w * weight_factor
            aggregated_bias += b * weight_factor
            total_loss += loss * weight_factor

        return {
            "weights": aggregated_weights.tolist(),
            "bias": round(float(aggregated_bias), 6),
            "loss": round(float(total_loss), 6)
        }

    def evaluate(self, X_test: np.ndarray, y_test: np.ndarray, model_params: Dict[str, Any]) -> Dict[str, Any]:
        weights = np.array(model_params["weights"])
        bias = float(model_params.get("bias", 0.0))
        
        y_pred = X_test.dot(weights) + bias
        r2 = float(r2_score(y_test, y_pred))
        mse = float(mean_squared_error(y_test, y_pred))
        mae = float(mean_absolute_error(y_test, y_pred))
        
        return {
            "r2_score": round(r2, 4),
            "mse": round(mse, 4),
            "mae": round(mae, 4),
            "weights": [round(w, 4) for w in weights.tolist()],
            "bias": round(bias, 4)
        }
