import numpy as np
from typing import List, Dict, Any

class Aggregator:
    @staticmethod
    def aggregate_math_sums(sub_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Combine sum & count results from parallel basic calculation workers."""
        total_sum = sum(res.get("sum", 0) for res in sub_results)
        total_count = sum(res.get("count", 0) for res in sub_results)
        total_squared_sum = sum(res.get("squared_sum", 0) for res in sub_results)
        
        return {
            "total_sum": total_sum,
            "total_count": total_count,
            "average": round(total_sum / total_count, 4) if total_count > 0 else 0,
            "total_squared_sum": total_squared_sum
        }

    @staticmethod
    def aggregate_model_weights(worker_results: List[Dict[str, Any]], sample_counts: List[int]) -> Dict[str, Any]:
        """
        Federated Averaging (FedAvg): Weighted average of model parameters by worker sample sizes.
        w_new = sum(n_i * w_i) / sum(n_i)
        """
        total_samples = sum(sample_counts)
        if total_samples == 0 or not worker_results:
            return {}

        first_weights = np.array(worker_results[0]["weights"])
        aggregated_weights = np.zeros_like(first_weights, dtype=float)
        
        first_bias = float(worker_results[0].get("bias", 0.0))
        aggregated_bias = 0.0

        for i, res in enumerate(worker_results):
            w = np.array(res["weights"])
            b = float(res.get("bias", 0.0))
            weight_factor = sample_counts[i] / total_samples
            
            aggregated_weights += w * weight_factor
            aggregated_bias += b * weight_factor

        return {
            "weights": aggregated_weights.tolist(),
            "bias": round(float(aggregated_bias), 6)
        }

    @staticmethod
    def aggregate_random_forest(worker_results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Combine trained decision trees from multiple workers into a unified ensemble."""
        all_trees = []
        for res in worker_results:
            all_trees.extend(res.get("trees", []))
        return {"trees": all_trees, "total_trees": len(all_trees)}

    @staticmethod
    def aggregate_kmeans_centroids(worker_results: List[Dict[str, Any]], k: int) -> List[List[float]]:
        """Combine cluster sums and counts from workers to derive global centroids."""
        sum_clusters = None
        count_clusters = None

        for res in worker_results:
            c_sums = np.array(res["cluster_sums"])
            c_counts = np.array(res["cluster_counts"])
            
            if sum_clusters is None:
                sum_clusters = np.zeros_like(c_sums, dtype=float)
                count_clusters = np.zeros_like(c_counts, dtype=float)
                
            sum_clusters += c_sums
            count_clusters += c_counts

        new_centroids = []
        for i in range(k):
            if count_clusters[i] > 0:
                new_centroids.append((sum_clusters[i] / count_clusters[i]).tolist())
            else:
                new_centroids.append(sum_clusters[i].tolist())
                
        return new_centroids
