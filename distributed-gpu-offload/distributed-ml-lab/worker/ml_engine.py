import numpy as np
import time
from typing import Dict, Any, Tuple
from sklearn.tree import DecisionTreeClassifier
from sklearn.ensemble import RandomForestClassifier

class LocalMLEngine:
    @staticmethod
    def compute_basic_range(start: int, end: int) -> Dict[str, Any]:
        t0 = time.time()
        nums = np.arange(start, end + 1, dtype=np.float64)
        total_sum = float(np.sum(nums))
        total_count = len(nums)
        squared_sum = float(np.sum(nums ** 2))
        compute_time = time.time() - t0
        
        return {
            "sum": total_sum,
            "count": total_count,
            "squared_sum": squared_sum,
            "compute_time": compute_time
        }

    @staticmethod
    def train_logistic_step(X_chunk: np.ndarray, y_chunk: np.ndarray, model_params: Dict[str, Any], lr: float = 0.05) -> Dict[str, Any]:
        t0 = time.time()
        n_samples, n_features = X_chunk.shape
        
        weights = np.array(model_params.get("weights", np.zeros(n_features, dtype=float)))
        bias = float(model_params.get("bias", 0.0))
        
        # Forward pass
        z = X_chunk.dot(weights) + bias
        y_prob = 1 / (1 + np.exp(-np.clip(z, -25, 25)))
        
        # Loss
        loss = -np.mean(y_chunk * np.log(y_prob + 1e-15) + (1 - y_chunk) * np.log(1 - y_prob + 1e-15))
        
        # Gradient
        dz = y_prob - y_chunk
        dw = (1 / n_samples) * X_chunk.T.dot(dz)
        db = (1 / n_samples) * np.sum(dz)
        
        # Local step update
        new_weights = weights - lr * dw
        new_bias = bias - lr * db
        
        return {
            "weights": new_weights.tolist(),
            "bias": float(new_bias),
            "loss": float(loss),
            "sample_count": n_samples,
            "compute_time": time.time() - t0
        }

    @staticmethod
    def train_linear_step(X_chunk: np.ndarray, y_chunk: np.ndarray, model_params: Dict[str, Any], lr: float = 0.01) -> Dict[str, Any]:
        t0 = time.time()
        n_samples, n_features = X_chunk.shape
        
        weights = np.array(model_params.get("weights", np.zeros(n_features, dtype=float)))
        bias = float(model_params.get("bias", 0.0))
        
        y_pred = X_chunk.dot(weights) + bias
        error = y_pred - y_chunk
        loss = np.mean(error ** 2)
        
        dw = (2 / n_samples) * X_chunk.T.dot(error)
        db = (2 / n_samples) * np.sum(error)
        
        new_weights = weights - lr * dw
        new_bias = bias - lr * db
        
        return {
            "weights": new_weights.tolist(),
            "bias": float(new_bias),
            "loss": float(loss),
            "sample_count": n_samples,
            "compute_time": time.time() - t0
        }

    @staticmethod
    def train_decision_tree_chunk(X_chunk: np.ndarray, y_chunk: np.ndarray, max_depth: int = 5) -> Dict[str, Any]:
        t0 = time.time()
        dt = DecisionTreeClassifier(max_depth=max_depth, random_state=42)
        dt.fit(X_chunk, y_chunk)
        
        return {
            "tree_model": dt,
            "sample_count": len(X_chunk),
            "compute_time": time.time() - t0
        }

    @staticmethod
    def train_random_forest_chunk(X_chunk: np.ndarray, y_chunk: np.ndarray, n_estimators: int = 15) -> Dict[str, Any]:
        t0 = time.time()
        rf = RandomForestClassifier(n_estimators=n_estimators, max_depth=6, random_state=42)
        rf.fit(X_chunk, y_chunk)
        
        return {
            "rf_model": rf,
            "sample_count": len(X_chunk),
            "compute_time": time.time() - t0
        }

    @staticmethod
    def train_kmeans_step(X_chunk: np.ndarray, centroids: np.ndarray) -> Dict[str, Any]:
        t0 = time.time()
        k = len(centroids)
        distances = np.linalg.norm(X_chunk[:, np.newaxis] - centroids, axis=2)
        cluster_assignments = np.argmin(distances, axis=1)
        
        cluster_sums = np.zeros((k, X_chunk.shape[1]), dtype=float)
        cluster_counts = np.zeros(k, dtype=float)
        inertia = 0.0

        for i in range(k):
            mask = (cluster_assignments == i)
            count = np.sum(mask)
            cluster_counts[i] = count
            if count > 0:
                cluster_sums[i] = np.sum(X_chunk[mask], axis=0)
                inertia += np.sum((X_chunk[mask] - centroids[i]) ** 2)

        return {
            "cluster_sums": cluster_sums.tolist(),
            "cluster_counts": cluster_counts.tolist(),
            "inertia": float(inertia),
            "sample_count": len(X_chunk),
            "compute_time": time.time() - t0
        }
