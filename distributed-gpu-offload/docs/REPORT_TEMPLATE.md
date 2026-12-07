# Performance Evaluation Report - Distributed GPU Offloading

**Course:** CSC-334 Parallel and Distributed Computing  **Author:** _your name / roll no._  **Date:** _..._

## 1. Abstract
_Two or three sentences: what was measured, headline speed-up, headline overhead._

## 2. Test bed
| | Client laptop | Worker node |
|---|---|---|
| CPU | | |
| RAM | | |
| GPU / VRAM | (iGPU / low-end, e.g. 500 MB) | (NVIDIA ..., 4 GB+) |
| OS / driver / FFmpeg version | | |
| Link | CAT6 direct cable / Wi-Fi (state band + link speed) | |
| Measured RTT (`cli.py ping`) | | |

## 3. Methodology
* Inputs: synthetic clips from `benchmarks/make_test_videos.py` and/or real footage (list name, resolution, duration, size).
* Settings: bitrate _8M_, preset _Balanced_, resolutions _720p / 1080p_, local encoder _libx264 (CPU)_ vs remote _h264_nvenc_.
* Each case repeated **N = 3** times; mean +/- std-dev reported. Command used:
  `python benchmarks/benchmark.py --host 192.168.1.1 --token ... --inputs ... --runs 3`
* Timing definitions (all wall-clock, measured on the client):

| Symbol | Meaning |
|---|---|
| `T_local` | FFmpeg render time on the client laptop |
| `T_up`, `T_down` | Upload / download time (includes checksum verification on the receiving side) |
| `T_gpu` | Render time on the worker (queue time excluded) |
| `T_remote` | End-to-end time = hash + `T_up` + queue + `T_gpu` + `T_down` |

## 4. Results
_Paste `benchmarks/results/results.md` here and embed the charts:_

![time](../benchmarks/results/time_comparison.png)
![breakdown](../benchmarks/results/remote_breakdown.png)
![speedup](../benchmarks/results/speedup.png)

## 5. Analysis
**Speed-up factor**  `S_total = T_local / T_remote`  and  `S_compute = T_local / T_gpu`.

**Network transfer overhead**  `O = (T_up + T_down) / T_remote x 100 %`.

**Break-even point.** Offloading pays off when `T_local > T_up + T_gpu + T_down`. With measured link
throughput `B` (MB/s), input size `s_in`, output size `s_out`: `s_in/B + s_out/B < T_local - T_gpu`.
_Discuss where your measurements cross S = 1 (small/short clips are dominated by the fixed handshake + hashing cost)._

**Amdahl-style view.** The transfer and hashing steps are serial; only encoding is accelerated.
With serial fraction `f = O/100`, the maximum speed-up is bounded by `1 / (f + (1-f)/S_compute)`.

**Resource utilisation** (from the CSV): client CPU avg during local render vs while offloaded;
worker GPU utilisation (avg/max) and peak VRAM; link utilisation `= throughput / link capacity`.

## 6. Robustness tests
| Scenario | How induced | Expected | Observed |
|---|---|---|---|
| Cable unplugged mid-upload | pull the cable for 5 s | upload resumes from last byte | |
| Cable unplugged mid-render | pull the cable for 10 s | client re-attaches, progress continues | |
| Corrupted transfer | `tests/test_system.py` / flip a byte | SHA-256 mismatch -> automatic retry | |
| Wrong token / daemon down | | clear error message, no crash | |
| Cancel during render | GUI Cancel | FFmpeg stopped, files cleaned | |

## 7. Conclusion
_Summarise when remote offloading is worthwhile, the dominant bottleneck, and possible improvements
(compressed transfer, parallel multi-GPU workers, chunked/segmented encoding)._
