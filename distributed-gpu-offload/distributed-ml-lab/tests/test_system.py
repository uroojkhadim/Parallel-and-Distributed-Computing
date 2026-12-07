import unittest
import asyncio
import os
import sys
import time
import numpy as np

base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(base_dir, "backend"))
sys.path.insert(0, os.path.join(base_dir, "worker"))

from coordinator.config import settings
from coordinator.scheduler import TaskScheduler
from coordinator.aggregator import Aggregator
from resource_monitor import ResourceMonitor
from ml_engine import LocalMLEngine

class TestDistributedSystem(unittest.TestCase):
    def test_scheduler_partition(self):
        chunks = TaskScheduler.partition_range(1, 100000, 3)
        self.assertEqual(len(chunks), 3)
        self.assertEqual(chunks[0]["start"], 1)
        self.assertEqual(chunks[0]["end"], 33334)
        self.assertEqual(chunks[1]["start"], 33335)
        self.assertEqual(chunks[1]["end"], 66668)
        self.assertEqual(chunks[2]["start"], 66669)
        self.assertEqual(chunks[2]["end"], 100000)

    def test_aggregator_math(self):
        sub_results = [
            {"sum": 100, "count": 10, "squared_sum": 1000},
            {"sum": 200, "count": 20, "squared_sum": 2000}
        ]
        agg = Aggregator.aggregate_math_sums(sub_results)
        self.assertEqual(agg["total_sum"], 300)
        self.assertEqual(agg["total_count"], 30)
        self.assertEqual(agg["average"], 10.0)

    def test_resource_monitor(self):
        cpu = ResourceMonitor.get_cpu_percent()
        ram = ResourceMonitor.get_ram_percent()
        cores = ResourceMonitor.get_cpu_cores()
        self.assertGreater(cores, 0)
        self.assertGreaterEqual(cpu, 0.0)
        self.assertGreaterEqual(ram, 0.0)

    def test_local_ml_engine(self):
        X = np.random.randn(100, 4)
        y = np.random.randint(0, 2, 100)
        params = {"weights": [0, 0, 0, 0], "bias": 0.0}
        step = LocalMLEngine.train_logistic_step(X, y, params)
        self.assertIn("weights", step)
        self.assertEqual(len(step["weights"]), 4)

if __name__ == "__main__":
    unittest.main()
