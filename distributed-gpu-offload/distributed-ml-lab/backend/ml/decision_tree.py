import numpy as np
from typing import List, Dict, Any, Tuple
from ml.base import BaseDistributedML
from sklearn.tree import DecisionTreeClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, confusion_matrix

class DistributedDecisionTree(BaseDistributedML):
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
        # Decision tree sub-models trained on chunks act as an ensemble voter
        trees_data = [res.get("tree_model") for res in worker_results if res.get("tree_model")]
        return {"tree_models": trees_data}

    def evaluate(self, X_test: np.ndarray, y_test: np.ndarray, model_params: Dict[str, Any]) -> Dict[str, Any]:
        # Majority voting across local tree models trained by workers
        trees = model_params.get("tree_models", [])
        if not trees:
            return {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1_score": 0.0, "confusion_matrix": []}

        preds_list = []
        for tree in trees:
            if isinstance(tree, DecisionTreeClassifier):
                preds_list.append(tree.predict(X_test))

        if not preds_list:
            return {"accuracy": 0.0, "precision": 0.0, "recall": 0.0, "f1_score": 0.0, "confusion_matrix": []}

        # Majority Vote
        stacked = np.column_stack(preds_list)
        y_pred = [np.bincount(row).argmax() for row in stacked]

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
            "num_sub_trees": len(trees)
        }
