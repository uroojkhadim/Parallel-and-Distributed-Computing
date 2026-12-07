from abc import ABC, abstractmethod
from typing import Dict, Any, List, Tuple
import numpy as np

class BaseDistributedML(ABC):
    """Abstract Base Class for Distributed Machine Learning Algorithms."""

    @abstractmethod
    def prepare_chunks(self, X: np.ndarray, y: np.ndarray, num_workers: int) -> List[Tuple[np.ndarray, np.ndarray]]:
        """Split dataset into chunks for workers."""
        pass

    @abstractmethod
    def aggregate_iteration(self, worker_results: List[Dict[str, Any]], sample_counts: List[int]) -> Dict[str, Any]:
        """Aggregate partial results or parameter updates from workers."""
        pass

    @abstractmethod
    def evaluate(self, X_test: np.ndarray, y_test: np.ndarray, model_params: Dict[str, Any]) -> Dict[str, Any]:
        """Evaluate final model performance (Accuracy, Precision, Recall, F1, Loss, etc.)."""
        pass
