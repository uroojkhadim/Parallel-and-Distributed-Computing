import math
import logging
from typing import List, Dict, Any

logger = logging.getLogger("coordinator.scheduler")

class TaskScheduler:
    @staticmethod
    def partition_range(start: int, end: int, num_workers: int) -> List[Dict[str, int]]:
        """Splits an integer range [start, end] into sub-ranges for workers."""
        total = end - start + 1
        chunk_size = math.ceil(total / num_workers)
        chunks = []
        curr = start
        
        for i in range(num_workers):
            sub_end = min(curr + chunk_size - 1, end)
            if curr <= end:
                chunks.append({"start": curr, "end": sub_end, "count": sub_end - curr + 1})
                curr = sub_end + 1
        return chunks

    @staticmethod
    def partition_dataset_indices(total_records: int, worker_states: List[Dict[str, Any]], load_balanced: bool = False) -> List[Dict[str, int]]:
        """
        Splits dataset indices [0, total_records - 1] across workers.
        If load_balanced is True, assigns proportional row counts based on inverse worker CPU load.
        """
        num_workers = len(worker_states)
        if num_workers == 0:
            return []

        if not load_balanced:
            # Equal partition
            chunk_size = math.ceil(total_records / num_workers)
            chunks = []
            start = 0
            for i in range(num_workers):
                end = min(start + chunk_size, total_records)
                if start < total_records:
                    chunks.append({"worker_id": worker_states[i]["worker_id"], "start": start, "end": end, "count": end - start})
                    start = end
            return chunks
        else:
            # Load Balanced Partition based on CPU & RAM capacity score
            # Score = (100 - CPU%) * Cores
            weights = []
            for w in worker_states:
                available_cpu = max(10, 100 - w.get("cpu_percent", 50))
                cores = w.get("cpu_cores", 4)
                weight = available_cpu * cores
                weights.append(weight)

            total_weight = sum(weights)
            chunks = []
            start = 0
            for i in range(num_workers):
                fraction = weights[i] / total_weight
                count = int(round(total_records * fraction))
                if i == num_workers - 1:
                    end = total_records # ensure all remainder is assigned
                else:
                    end = min(start + count, total_records)
                    
                actual_count = max(0, end - start)
                chunks.append({"worker_id": worker_states[i]["worker_id"], "start": start, "end": end, "count": actual_count})
                start = end
            return chunks
