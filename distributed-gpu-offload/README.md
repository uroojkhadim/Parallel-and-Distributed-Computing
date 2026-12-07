# Distributed Task Offloading & Remote GPU Rendering System

**CSC-334 - Parallel and Distributed Computing**

Offload heavy video-transcoding jobs from a resource-constrained laptop to a remote workstation with an
NVIDIA GPU. The client uploads the file over a direct LAN link, the worker renders it with
**FFmpeg + NVENC** (hardware-accelerated), streams live progress back, and the client downloads and
verifies the result.

```
+--------------------------------------------------------------------------------+
|                           CLIENT LAPTOP (client/app.py)                        |
|  [CustomTkinter GUI] -> [file picker + settings] -> [resumable TCP client]     |
+--------------------------------------------------------------------------------+
                  |  TCP :5050  (direct CAT6 / Wi-Fi)    ^  progress + result
                  v                                      |
+--------------------------------------------------------------------------------+
|                        REMOTE WORKER (server/server.py)                        |
|  [socket listener] -> [job queue manager] -> [FFmpeg h264_nvenc / NVDEC (CUDA)]|
+--------------------------------------------------------------------------------+
```

## Features mapped to the marking scheme

| Task | Marks | Where it is implemented |
|---|---|---|
| 1. Networking & handshake | 20 | `docs/NETWORK_SETUP.md` (static IPs 192.168.1.1/.2), `HELLO`/`HELLO_ACK` version + token handshake, `PING`/`PONG` latency probe (min/avg/max RTT, loss %), friendly connection errors - `common/protocol.py`, `client/net_client.py::check_worker`, `server/server.py` |
| 2. GPU daemon | 25 | Threaded socket daemon + single GPU worker queue (`server/engine.py`), whitelist-validated settings, optional shared-secret auth, `h264_nvenc`/`hevc_nvenc` with `-hwaccel cuda` decode (`common/media.py`), real NVENC self-test at start-up, GPU utilisation sampling via `nvidia-smi` |
| 3. Client GUI | 25 | `client/app.py` - CustomTkinter dark UI: file picker, resolution / bitrate / preset / encoder, server IP+port+token, Test Connection, live log terminal, progress bar, local-baseline button, cancel |
| 4. Progress & robustness | 15 | Server pushes `PROGRESS` events (%, fps, speed, ETA) parsed from FFmpeg `-progress`; heartbeats every 5 s; **SHA-256 verification both directions**; **resumable upload/download** (byte offsets); automatic reconnect + re-attach to a running job with exponential back-off; timeouts everywhere; cancel support |
| 5. Benchmarking | 15 | `benchmarks/benchmark.py` (local vs remote, speed-up, overhead %, GPU/CPU utilisation) -> CSV + Markdown, `plot_results.py` charts, `docs/REPORT_TEMPLATE.md` |

## Repository layout

```
client/        app.py (GUI) | cli.py (headless) | net_client.py | local_render.py | requirements.txt
server/        server.py (daemon) | engine.py (queue + GPU engine) | offload-worker.service
common/        protocol.py (wire format) | media.py (FFmpeg) | metrics.py (GPU/CPU samplers)
benchmarks/    benchmark.py | plot_results.py | make_test_videos.py | results/
docs/          NETWORK_SETUP.md | REPORT_TEMPLATE.md | screenshots/
tests/         test_system.py  (end-to-end + connection-cut/resume tests)
```

> `common/` is shared code - **clone the whole repository on both machines**.

## 1. Network setup

Give the machines static IPs on one subnet (details for Windows / Linux / macOS / Wi-Fi in
[`docs/NETWORK_SETUP.md`](docs/NETWORK_SETUP.md)):

| Server (GPU worker) | Client (laptop) |
|---|---|
| `192.168.1.1/24` | `192.168.1.2/24` |

Open TCP port 5050 on the server firewall, then check `ping 192.168.1.1` from the client.

## 2. Server (GPU worker) setup

Requirements: Python 3.9+, NVIDIA driver (`nvidia-smi` works), **FFmpeg built with NVENC**.

```bash
git clone <your-repo-url> && cd distributed-gpu-offload

# FFmpeg: Ubuntu -> sudo apt install ffmpeg      Windows -> winget install Gyan.FFmpeg   (or choco install ffmpeg)
ffmpeg -hide_banner -encoders | grep nvenc       # Windows: ffmpeg -encoders | findstr nvenc   -> must list h264_nvenc

python server/server.py --host 0.0.0.0 --port 5050 --token mysecret
```

On start-up the daemon prints the detected GPU and runs a real 0.2 s NVENC test encode. Useful flags:

| Flag | Meaning |
|---|---|
| `--token SECRET` (or env `OFFLOAD_TOKEN`) | shared secret clients must present |
| `--workdir DIR` | where uploads / outputs are staged (default `./workspace`) |
| `--cpu-fallback` | encode with libx264 if NVENC is unavailable (useful for testing without a GPU) |
| `--legacy-presets` | use `fast/medium/slow` NVENC presets for FFmpeg < 4.4 |
| `--max-size-gb`, `--idle-timeout` | upload size cap, stalled-transfer timeout |

Run as a background service: Linux - `server/offload-worker.service` (systemd); Windows - Task Scheduler
("At log on", action `python server\server.py ...`).

## 3. Client setup

```bash
cd distributed-gpu-offload
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r client/requirements.txt
python client/app.py
```

1. Enter the server IP (`192.168.1.1`), port, token -> **Test Connection** (shows RTT, GPU name, NVENC status).
2. **Browse** for a video, choose resolution / bitrate / preset / encoder, pick an output folder.
3. **Render on Remote GPU** - watch upload -> GPU render -> download progress and the live log.
4. **Render Locally (baseline)** runs libx264 on the laptop for comparison.

Headless alternative (handy for demos and scripting):

```bash
python client/cli.py ping   --host 192.168.1.1 --token mysecret
python client/cli.py render input.mp4 --host 192.168.1.1 --token mysecret --resolution 1080p --bitrate 8M --preset Quality
```

## 4. Protocol summary

Transport: TCP. Control messages are length-prefixed JSON (`4-byte length + JSON`); file payloads are raw bytes
whose size was announced in the preceding message.

| Message | Dir. | Purpose |
|---|---|---|
| `HELLO {version, token}` -> `HELLO_ACK {gpu, nvenc, queue_depth, busy}` | C->S | handshake, auth, capability discovery |
| `PING {ts}` -> `PONG` | C->S | latency measurement |
| `SUBMIT {job_id, filename, size, sha256, settings}` -> `ACCEPT {offset}` | C->S | start / **resume** an upload (offset = bytes already stored) |
| raw bytes -> `TRANSFER_OK` / `TRANSFER_BAD` | | server verifies SHA-256; on mismatch client resends |
| `STATE`, `LOG`, `PROGRESS`, `HEARTBEAT`, `DONE`, `FAILED`, `CANCELLED` | S->C | live job events (each carries a `seq`) |
| `ATTACH {job_id, from_seq}` | C->S | reconnect to a running job without losing events |
| `GET_RESULT {job_id, offset}` -> `RESULT_META` + bytes | C->S | resumable, checksum-verified download |
| `CANCEL`, `CLEANUP`, `BYE` | C->S | abort job / free server disk / close |

## 5. Robustness features (Task 4)

* **Timeouts** - connect 5 s, idle 30 s on the client, 60 s on stalled uploads at the server; heartbeats make dead links detectable even while FFmpeg is silent.
* **Integrity** - SHA-256 of the input is checked by the worker; SHA-256 of the output is checked by the client; mismatches trigger an automatic retry.
* **Graceful recovery** - unplug the cable mid-upload/render/download and plug it back: the transfer resumes from the last byte and the client re-attaches to the running job (up to 5 attempts with exponential back-off).
* **Security hygiene** - settings are whitelisted (no shell injection), filenames sanitised, frame size capped, constant-time token comparison, disk-space and upload-size checks.
* Verified by `python -m unittest tests.test_system -v` (includes a TCP proxy that cuts the connection mid-upload).

## 6. Benchmarking (Task 5)

```bash
python benchmarks/make_test_videos.py                              # creates samples/ (720p..4K)
python benchmarks/benchmark.py --host 192.168.1.1 --token mysecret \
       --inputs samples/clip_720p_30s.mp4 samples/clip_1080p_60s.mp4 samples/clip_4k_60s.mp4 \
       --resolutions 720p 1080p --runs 3
python benchmarks/plot_results.py                                  # PNG charts in benchmarks/results/
```

Reported metrics: local time, remote total, upload / queue+render / download split, **speed-up factor**
(total and compute-only), **network overhead %**, link throughput (MB/s), worker GPU utilisation and VRAM,
client CPU while local vs offloaded. Fill in [`docs/REPORT_TEMPLATE.md`](docs/REPORT_TEMPLATE.md) with your numbers.

## 7. Demo (add your own captures)

![GUI](docs/screenshots/gui_main.png)
![Live progress](docs/screenshots/live_progress.png)
![Demo](docs/screenshots/demo.gif)

See `docs/screenshots/README.md` for the suggested capture list.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| `connection refused` / `timed out` | see the table in `docs/NETWORK_SETUP.md` |
| `NVENC is not available on this worker` | update the NVIDIA driver; use an FFmpeg build with `h264_nvenc`; test `ffmpeg -f lavfi -i testsrc -t 1 -c:v h264_nvenc -f null -` |
| `Unrecognized option 'preset' p4` / invalid preset | old FFmpeg: start the daemon with `--legacy-presets` |
| GUI does not start on Linux | `sudo apt install python3-tk` |
| Encoded file much larger/smaller than expected | adjust *Bitrate*; NVENC runs in VBR mode with max-rate = 1.5x |

## Possible extensions

PyTorch/CUDA tensor jobs behind the same queue (`engine.py` is the single extension point), multi-GPU worker pool,
segment-parallel encoding across several workers, TLS for the control channel.
