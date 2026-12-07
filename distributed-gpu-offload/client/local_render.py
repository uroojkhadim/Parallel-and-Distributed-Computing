"""Local (client-side) rendering, used as the baseline for the benchmark and the 'Render locally' button."""
import time
from pathlib import Path

from media import build_ffmpeg_cmd, probe_duration, run_ffmpeg
from metrics import CpuSampler


def render_local(src, dst, settings, encoder="libx264", on_progress=None, log=None, cancel_event=None):
    """Returns {seconds, cpu_avg, cpu_max, output_bytes}. Raises RuntimeError on failure, InterruptedError if cancelled."""
    settings = dict(settings, codec=encoder)
    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    cmd = build_ffmpeg_cmd(src, dst, settings, hwaccel=encoder.endswith("_nvenc"))
    duration = probe_duration(src)

    def prog(pct, fps, speed, eta):
        if on_progress:
            bits = [f"{fps:.0f} fps" if fps else None, f"{speed:.2f}x" if speed else None,
                    f"ETA {eta:.0f}s" if eta is not None else None]
            on_progress("local", None if pct is None else pct / 100.0, "Local render  " + "  ".join(b for b in bits if b))

    sampler = CpuSampler().start()
    t0 = time.perf_counter()
    rc, tail, cancelled = run_ffmpeg(cmd, duration, prog, log, cancel_event)
    seconds = time.perf_counter() - t0
    stats = sampler.stop()
    if cancelled:
        Path(dst).unlink(missing_ok=True)
        raise InterruptedError("local render cancelled")
    if rc != 0:
        raise RuntimeError(f"local ffmpeg failed ({rc}): " + " | ".join(tail[-3:]))
    return {"seconds": seconds, "output_bytes": Path(dst).stat().st_size, **stats}
