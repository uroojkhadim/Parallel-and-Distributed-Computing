import subprocess
import time
import sys
import os
import argparse

def launch_local_cluster():
    print("=" * 70)
    print("  DISTRIBUTED ML LAB PLATFORM - DEVELOPMENT MODE LAUNCHER")
    print("=" * 70)
    print("Launching FastAPI Coordinator + 3 Local Worker Agents (PC-01, PC-02, PC-03)...")
    
    base_dir = os.path.dirname(os.path.abspath(__file__))
    backend_main = os.path.join(base_dir, "backend", "main.py")
    worker_main = os.path.join(base_dir, "worker", "worker.py")

    processes = []

    try:
        # Start Coordinator
        print("[1/4] Starting Coordinator (HTTP: 8000, TCP: 5000)...")
        p_coord = subprocess.Popen([sys.executable, backend_main], cwd=os.path.join(base_dir, "backend"))
        processes.append(p_coord)
        time.sleep(2.5)

        # Start 3 Local Workers
        for i in range(1, 4):
            worker_id = f"PC-0{i}"
            print(f"[{i+1}/4] Starting Local Worker Agent {worker_id}...")
            p_w = subprocess.Popen([
                sys.executable, worker_main,
                "--coordinator-host", "127.0.0.1",
                "--coordinator-port", "5000",
                "--worker-id", worker_id
            ], cwd=os.path.join(base_dir, "worker"))
            processes.append(p_w)
            time.sleep(1.0)

        print("\n✅ All 3 Workers connected to Coordinator!")
        print("Coordinator API: http://localhost:8000")
        print("API Documentation: http://localhost:8000/docs")
        print("Press Ctrl+C to terminate all processes.")
        
        p_coord.wait()

    except KeyboardInterrupt:
        print("\nShutting down Coordinator and Workers...")
        for p in processes:
            p.terminate()
        print("Done.")

if __name__ == "__main__":
    launch_local_cluster()
