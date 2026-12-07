# Advanced MPI Module Guide (mpi4py)

## Overview
The platform includes an advanced **MPI (Message Passing Interface)** implementation using `mpi4py`.
In this mode:
* **Rank 0** = Coordinator / Master Node
* **Rank 1** = Worker 1 (PC-01)
* **Rank 2** = Worker 2 (PC-02)
* **Rank 3** = Worker 3 (PC-03)

## Installation Prerequisites
```bash
pip install mpi4py
```
*On Windows, Microsoft MPI (MS-MPI) is required.*

## Launching MPI Execution
To run across 4 local ranks:
```bash
mpiexec -n 4 python worker/mpi_worker.py
```

To run across 3 separate LAN computers:
Create a `hosts` file:
```text
192.168.1.100 slots=1
192.168.1.101 slots=1
192.168.1.102 slots=1
192.168.1.103 slots=1
```
Run:
```bash
mpiexec -f hosts -n 4 python worker/mpi_worker.py
```
