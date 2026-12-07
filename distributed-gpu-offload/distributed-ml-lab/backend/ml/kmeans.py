import numpy as np
from typing import List, Dict, Any, Tuple
from ml.base import BaseDistributedML
from sklearn.metrics import silhouette_score

class DistributedKMeans(BaseDistributedML):
    def prepare_chunks(self, X: np.ndarray, y: np.ndarray, num_workers: int) -> List[Tuple[np.ndarray, np.ndarray]]:
        n_samples = len(X)
        chunk_size = int(np.ceil(n_samples / num_workers))
        chunks = []
        for i in range(num_workers):
            start = i * chunk_size
            end = min(start + chunk_size, n_samples)
            if start < n_samples:
                chunks.append((X[start:end], y[start:end] if y is not None else np.zeros(end-start)))
        return chunks

    def aggregate_iteration(self, worker_results: List[Dict[str, Any]], sample_counts: List[int]) -> Dict[str, Any]:
        if not worker_results:
            return {}

        k = len(worker_results[0]["cluster_sums"])
        sum_clusters = np.zeros((k, len(worker_results[0]["cluster_sums"][0])), dtype=float)
        count_clusters = np.zeros(k, dtype=float)
        inertia_total = 0.0

        for res in worker_results:
            sum_clusters += np.array(res["cluster_sums"])
            count_clusters += np.array(res["cluster_counts"])
            inertia_total += float(res.get("inertia", 0.0))

        new_centroids = []
        for i in range(k):
            if count_clusters[i] > 0:
                new_centroids.append((sum_clusters[i] / count_clusters[i]).tolist())
            else:
                new_centroids.append(worker_results[0]["cluster_sums"][i])

        return {
            "centroids": new_centroids,
            "inertia": round(float(inertia_total), 4)
        }

    def evaluate(self, X_test: np.ndarray, y_test: np.ndarray, model_params: Dict[str, Any]) -> Dict[str, Any]:
        centroids = np.array(model_params["centroids"])
        
        # Calculate cluster assignments for X_test
        distances = np.linalg.norm(X_test[:, np.newaxis] - centroids, axis=2)
        cluster_labels = np.argmin(distances, axis=1)
        
        inertia = float(np.sum(np.min(distances, axis=1)**2))
        
        # Compute silhouette score if sample size is manageable
        sil_score = 0.0
        if len(X_test) > 10 and len(X_test) <= 5000 and len(np.unique(cluster_labels)) > 1:
            sil_score = float(silhouette_score(X_test, cluster_labels))

        return {
            "inertia": round(inertia, 4),
            "silhouette_score": round(sil_score, 4),
            "k_clusters": len(centroids),
            "centroids": [c for c in centroids.tolist()]
        }
