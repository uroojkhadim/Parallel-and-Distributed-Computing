#!/usr/bin/env python3
"""
Local-vs-remote benchmark (Task 5).  For every (input, resolution) pair it renders the file
locally on the client and offloaded to the GPU worker, then records timing, speed-up,
network overhead and resource utilisation.

    python benchmarks/benchmark.py --host 192.168.1.1 --token secret \
        --inputs samples/clip_720p.mp4 samples/clip_1080p.mp4 samples/clip_4k.mp4 \
        --resolutions 720p 1080p --runs 3

Outputs benchmarks/results/benchmark.csv and benchmarks/results/results.md
"""
import argparse
import csv
import statistics
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "common"), str(ROOT / "client")]

from local_render import render_local                 # noqa: E402
from metrics import CpuSampler                        # noqa: E402
from net_client import OffloadClient, OffloadError    # noqa: E402

FIELDS = ["file", "size_mb", "resolution", "run", "local_s", "remote_total_s", "hash_s", "upload_s",
          "queue_render_wait_s", "server_render_s", "download_s", "network_overhead_s", "overhead_pct",
          "speedup_total", "speedup_compute_only", "upload_MBps", "download_MBps", "gpu_util_avg",
          "gpu_util_max", "vram_max_mb", "local_cpu_avg", "client_cpu_avg_offloaded", "retries"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.1.1")
    ap.add_argument("--port", type=int, default=5050)
    ap.add_argument("--token", default="")
    ap.add_argument("--inputs", nargs="+", required=True)
    ap.add_argument("--resolutions", nargs="+", default=["720p", "1080p"])
    ap.add_argument("--bitrate", default="8M")
    ap.add_argument("--preset", default="Balanced")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--local-encoder", default="libx264", help="libx264 (CPU) or h264_nvenc if the client has NVENC")
    ap.add_argument("--remote-codec", default="h264_nvenc")
    ap.add_argument("--skip-local", action="store_true", help="only measure the remote path")
    ap.add_argument("--out", default=str(ROOT / "benchmarks" / "results" / "benchmark.csv"))
    a = ap.parse_args()

    client = OffloadClient(a.host, a.port, a.token, log=lambda m: None)
    try:
        info = client.check_worker()
    except OffloadError as exc:
        sys.exit(f"Worker unreachable: {exc}")
    print(f"Worker RTT avg {info['rtt_avg_ms']:.2f} ms | GPU: {info['gpu']} | NVENC: {info['nvenc']}")

    rows, work = [], Path(tempfile.mkdtemp(prefix="bench_"))
    for src in a.inputs:
        src = Path(src)
        for res in a.resolutions:
            for run in range(1, a.runs + 1):
                settings = {"resolution": res, "bitrate": a.bitrate, "preset": a.preset, "codec": a.remote_codec}
                print(f"== {src.name} -> {res} (run {run}/{a.runs})")
                local_s = local_cpu = None
                if not a.skip_local:
                    r = render_local(src, work / f"local_{src.stem}_{res}.mp4", settings, a.local_encoder)
                    local_s, local_cpu = r["seconds"], r.get("cpu_avg")
                    print(f"   local  : {local_s:.1f}s (cpu avg {local_cpu}%)")
                cpu = CpuSampler().start()
                r = client.render(src, work / "remote", settings)
                client_cpu = cpu.stop().get("cpu_avg")
                Path(r["output"]).unlink(missing_ok=True)
                overhead = r["upload_s"] + r["download_s"]
                row = {
                    "file": src.name, "size_mb": round(src.stat().st_size / 1e6, 1), "resolution": res, "run": run,
                    "local_s": None if local_s is None else round(local_s, 2),
                    "remote_total_s": round(r["total_s"], 2), "hash_s": round(r["hash_s"], 2),
                    "upload_s": round(r["upload_s"], 2), "queue_render_wait_s": round(r["render_wait_s"], 2),
                    "server_render_s": r["server_render_s"], "download_s": round(r["download_s"], 2),
                    "network_overhead_s": round(overhead, 2),
                    "overhead_pct": round(100 * overhead / r["total_s"], 1),
                    "speedup_total": None if local_s is None else round(local_s / r["total_s"], 2),
                    "speedup_compute_only": None if local_s is None or not r["server_render_s"] else round(local_s / r["server_render_s"], 2),
                    "upload_MBps": round(r["upload_MBps"], 1), "download_MBps": round(r["download_MBps"], 1),
                    "gpu_util_avg": r["gpu_util_avg"], "gpu_util_max": r["gpu_util_max"], "vram_max_mb": r["vram_max_mb"],
                    "local_cpu_avg": local_cpu, "client_cpu_avg_offloaded": client_cpu, "retries": r["retries"],
                }
                rows.append(row)
                print(f"   remote : {row['remote_total_s']}s total (upload {row['upload_s']}s, render {row['server_render_s']}s, "
                      f"download {row['download_s']}s) -> speed-up x{row['speedup_total']}")

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)

    cols = ["file", "resolution", "size_mb", "local_s", "remote_total_s", "upload_s", "server_render_s", "download_s",
            "overhead_pct", "speedup_total", "speedup_compute_only", "gpu_util_avg", "local_cpu_avg"]
    md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in rows:
        md.append("| " + " | ".join("-" if r[c] is None else str(r[c]) for c in cols) + " |")
    speeds = [r["speedup_total"] for r in rows if r["speedup_total"]]
    if speeds:
        md.append(f"\n**Mean end-to-end speed-up:** x{statistics.mean(speeds):.2f}  (min x{min(speeds):.2f}, max x{max(speeds):.2f})")
    (out.parent / "results.md").write_text("\n".join(md) + "\n")
    print("\n" + "\n".join(md))
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()
