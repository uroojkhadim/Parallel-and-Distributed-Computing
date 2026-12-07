#!/usr/bin/env python3
"""Headless client:  python client/cli.py ping --host 192.168.1.1
                    python client/cli.py render movie.mp4 --host 192.168.1.1 --resolution 1080p"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from media import CODECS, PRESETS, RESOLUTIONS            # noqa: E402
from net_client import Cancelled, OffloadClient, OffloadError   # noqa: E402
from protocol import DEFAULT_PORT                          # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("ping", "render"):
        p = sub.add_parser(name)
        p.add_argument("--host", default="192.168.1.1")
        p.add_argument("--port", type=int, default=DEFAULT_PORT)
        p.add_argument("--token", default="")
    r = sub.choices["render"]
    r.add_argument("file")
    r.add_argument("--outdir", default="./rendered")
    r.add_argument("--resolution", default="1080p", choices=list(RESOLUTIONS))
    r.add_argument("--bitrate", default="8M")
    r.add_argument("--preset", default="Balanced", choices=list(PRESETS))
    r.add_argument("--codec", default="h264_nvenc", choices=list(CODECS))
    a = ap.parse_args()
    client = OffloadClient(a.host, a.port, a.token)
    try:
        if a.cmd == "ping":
            info = client.check_worker()
            gpu = info["gpu"]
            print(f"Worker {info['worker']} online | handshake {info['handshake_ms']:.1f} ms | "
                  f"RTT min/avg/max {info['rtt_min_ms']:.2f}/{info['rtt_avg_ms']:.2f}/{info['rtt_max_ms']:.2f} ms | "
                  f"loss {info['loss_pct']:.0f}% | GPU: {gpu['name'] if gpu else 'none'} | NVENC: {info['nvenc']} | "
                  f"queue: {info['queue_depth']}")
            return
        last = {"line": ""}

        def prog(stage, frac, text):
            line = f"\r[{stage:8}] {'' if frac is None else f'{frac * 100:5.1f}% '} {text}".ljust(100)
            if line != last["line"]:
                last["line"] = line
                print(line, end="", flush=True)

        res = client.render(a.file, a.outdir, {"resolution": a.resolution, "bitrate": a.bitrate,
                                               "preset": a.preset, "codec": a.codec}, prog)
        print(f"\nDone -> {res['output']}  (upload {res['upload_s']:.1f}s, render {res['server_render_s']}s, "
              f"download {res['download_s']:.1f}s, total {res['total_s']:.1f}s)")
    except Cancelled:
        print("\nCancelled.")
    except OffloadError as exc:
        sys.exit(f"\nERROR: {exc}")


if __name__ == "__main__":
    main()
