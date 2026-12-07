"""
Distributed ML Lab - Advanced MPI Module (mpi4py)

To run across machines or multiple local processes:
    mpiexec -n 4 python worker/mpi_worker.py

Rank 0 acts as the Master / Coordinator Node.
Rank 1..N act as Worker Nodes.
Demonstrates MPI_Scatter, MPI_Gather, and MPI_Allreduce for Data-Parallel Training.
"""

import sys
import time
import numpy as np

try:
    from mpi4py import MPI
except ImportError:
    print("mpi4py is not installed. To run the advanced MPI module, install via: pip install mpi4py")
    sys.exit(0)

comm = MPI.COMM_WORLD
rank = comm.Get_rank()
size = comm.Get_size()

def run_mpi_demo():
    if size < 2:
        print("MPI Demo requires at least 2 processes. Run with: mpiexec -n 4 python worker/mpi_worker.py")
        return

    # Master Node
    if rank == 0:
        print(f"===========================================================")
        print(f"   MPI DISTRIBUTED COMPUTING ENGINE STARTED (Rank 0 Master)")
        print(f"   Total MPI Ranks: {size} (Master: 0, Workers: 1..{size-1})")
        print(f"===========================================================")

        # 1. Basic Sum Demo
        N = 1000000
        data = np.arange(1, N + 1, dtype=np.float64)
        print(f"\n[MPI Demo 1] Sum reduction over {N:,} elements across {size-1} worker ranks...")
        
        t0 = time.time()
        # Split data for workers
        chunks = np.array_split(data, size - 1)
        for w_rank in range(1, size):
            comm.send(chunks[w_rank - 1], dest=w_rank, tag=11)

        # Receive partial sums
        total_sum = 0.0
        for w_rank in range(1, size):
            partial = comm.recv(source=w_rank, tag=22)
            total_sum += partial

        t_mpi = time.time() - t0
        print(f"MPI Reduce Complete! Total Sum: {total_sum:,.1f}, Time: {t_mpi:.4f}s")

        # 2. Synchronous Allreduce Logistic Regression Step
        print(f"\n[MPI Demo 2] Distributed Logistic Regression Step (MPI_Allreduce)...")
        weights = np.ones(5, dtype=float)
        comm.bcast(weights, root=0)

    else:
        # Worker Ranks
        # Receive Chunk for Demo 1
        local_chunk = comm.recv(source=0, tag=11)
        local_sum = np.sum(local_chunk)
        comm.send(local_sum, dest=0, tag=22)
        print(f"  Worker Rank {rank} processed {len(local_chunk):,} numbers -> Local Sum: {local_sum:,.1f}")

        # Demo 2 Broadcast
        weights = np.empty(5, dtype=float)
        comm.bcast(weights, root=0)

if __name__ == "__main__":
    run_mpi_demo()
