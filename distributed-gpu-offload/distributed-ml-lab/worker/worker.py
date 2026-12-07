import asyncio
import argparse
import json
import struct
import logging
import socket
import sys
import time
import os
import numpy as np

from resource_monitor import ResourceMonitor
from task_executor import TaskExecutor

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] Worker: %(message)s"
)
logger = logging.getLogger("worker")

class WorkerAgent:
    def __init__(self, coordinator_host: str, coordinator_port: int, worker_id: str, token: str):
        self.coordinator_host = coordinator_host
        self.coordinator_port = coordinator_port
        self.worker_id = worker_id
        self.token = token
        
        self.executor = TaskExecutor()
        self.reader: asyncio.StreamReader = None
        self.writer: asyncio.StreamWriter = None
        self.running = True

        # State storage for multi-epoch iterative training
        self.active_task_id = None
        self.active_algorithm = None
        self.X_chunk = None
        self.y_chunk = None

    async def send_json(self, data: dict):
        payload = json.dumps(data).encode('utf-8')
        length_header = struct.pack('!I', len(payload))
        self.writer.write(length_header + payload)
        await self.writer.drain()

    async def read_json(self) -> dict:
        length_bytes = await self.reader.readexactly(4)
        length = struct.unpack('!I', length_bytes)[0]
        payload = await self.reader.readexactly(length)
        return json.loads(payload.decode('utf-8'))

    async def heartbeat_loop(self):
        while self.running:
            try:
                cpu_p = ResourceMonitor.get_cpu_percent()
                ram_p = ResourceMonitor.get_ram_percent()
                await self.send_json({
                    "type": "HEARTBEAT",
                    "worker_id": self.worker_id,
                    "cpu_percent": cpu_p,
                    "ram_percent": ram_p
                })
            except Exception as e:
                logger.warning(f"Heartbeat failed: {e}")
                break
            await asyncio.sleep(3)

    async def connect_and_register(self):
        logger.info(f"Connecting to Coordinator at {self.coordinator_host}:{self.coordinator_port}...")
        self.reader, self.writer = await asyncio.open_connection(self.coordinator_host, self.coordinator_port)

        reg_msg = {
            "type": "REGISTER",
            "token": self.token,
            "worker_id": self.worker_id,
            "hostname": ResourceMonitor.get_hostname(),
            "ip": ResourceMonitor.get_ip(),
            "cpu_cores": ResourceMonitor.get_cpu_cores(),
            "ram_gb": ResourceMonitor.get_ram_gb(),
            "gpu_info": ResourceMonitor.get_gpu_info()
        }
        await self.send_json(reg_msg)

        ack = await self.read_json()
        if ack.get("status") == "ACCEPTED":
            logger.info(f"Successfully registered worker '{self.worker_id}' with Coordinator!")
            asyncio.create_task(self.heartbeat_loop())
            return True
        else:
            logger.error(f"Registration rejected: {ack.get('error')}")
            return False

    async def listen(self):
        try:
            while self.running:
                msg = await self.read_json()
                msg_type = msg.get("type")

                if msg_type == "EXECUTE_SUBTASK":
                    asyncio.create_task(self.handle_subtask(msg))
                elif msg_type == "EXECUTE_ITERATION":
                    asyncio.create_task(self.handle_iteration(msg))

        except (asyncio.IncompleteReadError, ConnectionResetError):
            logger.warning("Lost TCP connection with Coordinator.")
        except Exception as e:
            logger.error(f"Error in worker listener loop: {e}")
        finally:
            self.running = False
            if self.writer:
                self.writer.close()

    async def handle_subtask(self, msg: dict):
        task_id = msg.get("task_id")
        task_type = msg.get("task_type")
        self.active_task_id = task_id
        logger.info(f"Executing new task {task_id} ({task_type})")

        try:
            await self.send_json({"type": "PROGRESS", "task_id": task_id, "progress": 15.0})

            if task_type == "BASIC_CALC":
                start_n = msg.get("start")
                end_n = msg.get("end")
                
                await self.send_json({"type": "PROGRESS", "task_id": task_id, "progress": 50.0})
                res = self.executor.execute_basic_calc(start_n, end_n)
                
                await self.send_json({"type": "PROGRESS", "task_id": task_id, "progress": 100.0})
                await self.send_json({
                    "type": "SUBTASK_COMPLETE",
                    "task_id": task_id,
                    "worker_id": self.worker_id,
                    "result": res
                })

            elif task_type in ["ML_TRAIN", "COMPARISON"]:
                self.active_algorithm = msg.get("algorithm")
                self.X_chunk = np.array(msg.get("X_chunk", []))
                self.y_chunk = np.array(msg.get("y_chunk", []))
                
                params = msg.get("params", {})
                model_params = params.get("model_params", {})

                await self.send_json({"type": "PROGRESS", "task_id": task_id, "progress": 50.0})
                
                res = self.executor.execute_ml_task(self.active_algorithm, self.X_chunk, self.y_chunk, model_params)

                await self.send_json({"type": "PROGRESS", "task_id": task_id, "progress": 100.0})
                
                # Serialized model for non-json serializable objects like sklearn DecisionTree
                if "tree_model" in res or "rf_model" in res:
                    # Keep models in res
                    pass
                    
                await self.send_json({
                    "type": "SUBTASK_COMPLETE",
                    "task_id": task_id,
                    "worker_id": self.worker_id,
                    "result": res
                })

        except Exception as e:
            logger.error(f"Execution error on task {task_id}: {e}")
            await self.send_json({
                "type": "SUBTASK_FAILED",
                "task_id": task_id,
                "error": str(e)
            })

    async def handle_iteration(self, msg: dict):
        task_id = msg.get("task_id")
        iteration = msg.get("iteration")
        model_params = msg.get("model_params", {})

        logger.info(f"Executing epoch iteration #{iteration} for task {task_id}")
        try:
            res = self.executor.execute_ml_task(self.active_algorithm, self.X_chunk, self.y_chunk, model_params)

            await self.send_json({
                "type": "SUBTASK_COMPLETE",
                "task_id": task_id,
                "worker_id": self.worker_id,
                "result": res
            })
        except Exception as e:
            logger.error(f"Iteration error on task {task_id}: {e}")
            await self.send_json({
                "type": "SUBTASK_FAILED",
                "task_id": task_id,
                "error": str(e)
            })

def main():
    parser = argparse.ArgumentParser(description="Distributed ML Lab Worker Agent")
    parser.add_argument("--coordinator-host", default=os.getenv("COORDINATOR_HOST", "127.0.0.1"), help="Coordinator IP Address")
    parser.add_argument("--coordinator-port", type=int, default=int(os.getenv("COORDINATOR_TCP_PORT", 5000)), help="Coordinator TCP Port")
    parser.add_argument("--worker-id", default=f"PC-{socket.gethostname()}", help="Unique Worker ID")
    parser.add_argument("--secret", default=os.getenv("SHARED_SECRET", "dist_ml_lab_secret_2026"), help="Shared auth secret")
    args = parser.parse_args()

    agent = WorkerAgent(args.coordinator_host, args.coordinator_port, args.worker_id, args.secret)
    
    loop = asyncio.get_event_loop()
    try:
        success = loop.run_until_complete(agent.connect_and_register())
        if success:
            loop.run_until_complete(agent.listen())
    except KeyboardInterrupt:
        logger.info("Worker shutting down.")
    except Exception as e:
        logger.error(f"Worker startup failed: {e}")

if __name__ == "__main__":
    main()
