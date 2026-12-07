# Architecture & Protocol Specification

## System Overview

```
                          🌐 Web Browser (React UI)
                                     │
                        WebSocket / HTTP REST API
                                     ▼
                        ⚡ FastAPI Coordinator (Master)
                        ├── Task Scheduler & Aggregator
                        └── Asyncio TCP Socket Server (Port 5000)
                                     │
             ┌───────────────────────┼───────────────────────┐
             ▼                       ▼                       ▼
      💻 PC-01 Worker         💻 PC-02 Worker         💻 PC-03 Worker
    (Socket + MultiCore)    (Socket + MultiCore)    (Socket + MultiCore)
```

## Socket Wire Protocol Format

All TCP control and data frames between Coordinator and Workers use **Length-Prefixed JSON**:
* `4-byte Big-Endian Unsigned Int`: length of following payload
* `JSON Payload UTF-8 String`: structured message dictionary

### Message Types
1. **REGISTER** (`Worker -> Coordinator`): Handshake with auth secret token, worker ID, hostname, IP, CPU cores, RAM GB, GPU details.
2. **REGISTER_ACK** (`Coordinator -> Worker`): Confirmation status (`ACCEPTED` / `REJECTED`).
3. **HEARTBEAT** (`Worker -> Coordinator`): Sent every 3 seconds with real `cpu_percent` and `ram_percent` stats.
4. **EXECUTE_SUBTASK** (`Coordinator -> Worker`): Assigns range calculation or dataset shard chunk.
5. **PROGRESS** (`Worker -> Coordinator`): Live progress updates (0% - 100%).
6. **SUBTASK_COMPLETE** (`Worker -> Coordinator`): Returns partial results, updated model parameters, or gradient vectors.
7. **EXECUTE_ITERATION** (`Coordinator -> Worker`): Broadcasts global aggregated weights for next training epoch.

## Fault Tolerance Strategy
* **Heartbeat Timeout:** If a worker misses heartbeats for >9 seconds, Coordinator flags node as `OFFLINE`.
* **Sub-task Reassignment:** Any uncompleted work assigned to the failed node is dynamically reassigned to remaining healthy worker nodes without stopping the job.
