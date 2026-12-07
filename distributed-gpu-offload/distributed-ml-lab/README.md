# Distributed ML Lab — Web-Based Parallel & Distributed Machine Learning Platform

**Course:** CSC-334 - Parallel and Distributed Computing Laboratory  
**Project Goal:** Turn 3 physical lab computers connected via LAN into a unified distributed machine learning and parallel computing cluster with a live Web Dashboard.

---

## 🌟 Architecture Overview

```text
               🌐 Web Browser (React + Vite Dashboard)
                                  │
                   WebSocket / HTTP REST API
                                  ▼
                     ⚡ FastAPI Coordinator
                   ├── Task Scheduler & Load Balancer
                   ├── FedAvg Weight Aggregator
                   └── Asyncio TCP Socket Server (Port 5000)
                                  │
         ┌────────────────────────┼────────────────────────┐
         ▼                        ▼                        ▼
  💻 PC-01 Worker          💻 PC-02 Worker          💻 PC-03 Worker
(Socket + MultiCore)     (Socket + MultiCore)     (Socket + MultiCore)
```

---

## 🚀 Key Features

* **Real 3-PC LAN Distribution:** Actual network socket communication over TCP; no simulated workers.
* **Master-Worker TCP Protocol:** Structured JSON length-prefixed frames (`REGISTER`, `HEARTBEAT`, `EXECUTE_SUBTASK`, `SUBTASK_COMPLETE`).
* **Multi-Core Local Parallelism:** Python `multiprocessing.Pool` utilizes all local CPU cores inside each PC.
* **Federated Parameter Aggregation (FedAvg):** Synchronous data-parallel training for Logistic Regression & Linear Regression across workers.
* **Supported ML Algorithms:**
  1. Logistic Regression (FedAvg Iterative)
  2. Linear Regression (FedAvg Iterative)
  3. Decision Tree (Ensemble Voting)
  4. Random Forest (Distributed Estimators)
  5. K-Means (Centroid Reduction)
* **Real-time Web Dashboard:** Built with React, Vite, Tailwind CSS, Recharts, and WebSockets.
* **Level 1 Basic Computing Demo:** 100,000 calculation offloading with Speedup ($S = T_1/T_p$) and Efficiency ($E = S/p$) calculation.
* **1 PC vs 2 PC vs 3 PC Benchmark Suite:** Empirical comparison tables & visual bar charts.
* **Fault Tolerance:** Dynamic worker failure detection and sub-task reassignment.
* **Dynamic Load Balancing:** Weighted dataset partitioning based on worker CPU capacity.
* **Advanced MPI Module:** Multi-process data parallelism using `mpi4py`.

---

## 📂 Repository Structure

```text
distributed-ml-lab/
│
├── frontend/             # React + Vite + Tailwind Dashboard
│   ├── src/
│   │   ├── components/   # WorkerCard, MetricCard, ProgressBar, StatusBadge
│   │   ├── context/      # SocketContext (Real-time WebSocket provider)
│   │   ├── pages/        # Dashboard, Workers, Tasks, BasicDemo, MLExperiments, Comparison, Results, Datasets, HowItWorks, Settings
│   │   └── services/     # API Client
│   └── package.json
│
├── backend/              # FastAPI Coordinator Server
│   ├── coordinator/      # Scheduler, TaskManager, WorkerManager, Aggregator, TCPServer
│   ├── api/              # REST Endpoints (Workers, Tasks, Experiments, Datasets)
│   ├── ml/               # Distributed ML Algorithms
│   ├── main.py           # FastAPI Main Application
│   └── requirements.txt
│
├── worker/               # Worker Agent Daemon
│   ├── worker.py         # Worker CLI Agent
│   ├── task_executor.py  # Local Multiprocessing Core Executor
│   ├── resource_monitor.py # Real psutil CPU/RAM/GPU Sampler
│   ├── ml_engine.py      # Local ML Chunk Calculation Engine
│   └── mpi_worker.py     # Advanced MPI (mpi4py) Implementation
│
├── datasets/             # Sample Datasets (student_performance.csv, iris.csv)
├── tests/                # System Unit Tests (test_system.py)
├── docs/                 # ARCHITECTURE.md, NETWORK_SETUP.md, MPI_GUIDE.md
├── start_dev.py          # Local Development Mode Launcher
└── .env.example
```

---

## 🛠️ Installation & Quick Start

### 1. Prerequisites
- Python 3.9+ installed on all machines
- Node.js 18+ (for frontend development)

### 2. Install Backend & Worker Dependencies
```bash
cd distributed-ml-lab
pip install -r backend/requirements.txt
```

---

## 🧪 Option A: Local Development Mode (1 Computer Testing)

Run Coordinator and 3 local worker processes (`PC-01`, `PC-02`, `PC-03`) automatically:

```bash
python start_dev.py
```

Open your browser to:
- **Web Dashboard:** [http://localhost:8000](http://localhost:8000)
- **API Documentation:** [http://localhost:8000/docs](http://localhost:8000/docs)

---

## 🖥️ Option B: Real 3-PC Lab Cluster Mode (3 Machines on LAN)

### Step 1: Configure Coordinator IP
On the designated Coordinator computer (e.g. `192.168.1.100`), start the backend:

```bash
cd backend
python main.py
```

### Step 2: Start Worker 1 on PC-01
On physical PC-01 (`192.168.1.101`):
```bash
python worker/worker.py --coordinator-host 192.168.1.100 --coordinator-port 5000 --worker-id PC-01
```

### Step 3: Start Worker 2 on PC-02
On physical PC-02 (`192.168.1.102`):
```bash
python worker/worker.py --coordinator-host 192.168.1.100 --coordinator-port 5000 --worker-id PC-02
```

### Step 4: Start Worker 3 on PC-03
On physical PC-03 (`192.168.1.103`):
```bash
python worker/worker.py --coordinator-host 192.168.1.100 --coordinator-port 5000 --worker-id PC-03
```

All 3 PCs will register on the Coordinator dashboard!

---

## 📊 Demo Scenarios for Students

### Scenario 1: University Smart Admission Predictor
1. Open the Web Dashboard -> **ML Training**.
2. Select Dataset: `student_performance.csv` (100,000 records).
3. Select Algorithm: `Logistic Regression`.
4. Select Workers: `3`.
5. Click **START DISTRIBUTED TRAINING**.
6. Observe dataset splitting across PC-01, PC-02, and PC-03, live progress bars, epoch weight updates, and final Model Accuracy & Confusion Matrix.

### Scenario 2: Speedup & Efficiency Benchmarking (1 PC vs 2 PC vs 3 PC)
1. Open **1 vs 2 vs 3 PC** page.
2. Click **Run Benchmark Comparison**.
3. System executes training sequentially with 1 worker, 2 workers, and 3 workers.
4. View empirical Speedup ($S = T_1/T_p$) and Efficiency ($E = S/p$) bar charts.

---

## 🔬 Unit Testing

To run system unit tests:
```bash
python -m unittest tests/test_system.py -v
```

---

## 📘 Advanced MPI Mode
For advanced distributed demonstration using MPI:
```bash
mpiexec -n 4 python worker/mpi_worker.py
```
See [`docs/MPI_GUIDE.md`](docs/MPI_GUIDE.md) for full instructions.
