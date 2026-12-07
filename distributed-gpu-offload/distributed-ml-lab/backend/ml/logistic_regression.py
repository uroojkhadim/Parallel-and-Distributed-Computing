import numpy as np
from typing import List, Dict, Any, Tuple
from ml.base import BaseDistributedML
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix

class DistributedLogisticRegression(BaseDistributedML):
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
        
        z = X_test.dot(weights) + bias
        y_prob = 1 / (1 + np.exp(-np.clip(z, -25, 25)))
        y_pred = (y_prob >= 0.5).astype(int)
        
        acc = float(accuracy_score(y_test, y_pred))
        prec = float(precision_score(y_test, y_pred, average='weighted', zero_division=0))
        rec = float(recall_score(y_test, y_pred, average='weighted', zero_division=0))
        f1 = float(f1_score(y_test, y_pred, average='weighted', zero_division=0))
        cm = confusion_matrix(y_test, y_pred).tolist()

        return {
            "accuracy": round(acc, 4),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1_score": round(f1, 4),
            "confusion_matrix": cm,
            "weights": [round(w, 4) for w in weights.tolist()],
            "bias": round(bias, 4)
        }
