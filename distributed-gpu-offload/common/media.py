"""FFmpeg helpers shared by the server (GPU / NVENC) and the client (local baseline)."""
import os
import re
import shutil
import subprocess
import threading
from collections import deque

RESOLUTIONS = {"Original": None, "2160p": 2160, "1440p": 1440, "1080p": 1080, "720p": 720, "480p": 480}
PRESETS = ("Fast", "Balanced", "Quality")
CODECS = {
    "h264_nvenc": "H.264 (NVENC GPU)",
    "hevc_nvenc": "HEVC (NVENC GPU)",
    "libx264": "H.264 (CPU)",
}
NVENC_PRESETS = {"Fast": "p2", "Balanced": "p4", "Quality": "p6"}           # FFmpeg >= 4.4
NVENC_LEGACY_PRESETS = {"Fast": "fast", "Balanced": "medium", "Quality": "slow"}
X264_PRESETS = {"Fast": "veryfast", "Balanced": "medium", "Quality": "slow"}
BITRATE_RE = re.compile(r"^\d{1,5}[kKmM]$")


def ffmpeg_bin():
    return os.environ.get("FFMPEG_BIN", "ffmpeg")


def ffprobe_bin():
    return os.environ.get("FFPROBE_BIN", "ffprobe")


def validate_settings(s):
    """Whitelist-validate untrusted render settings; returns a clean copy."""
    out = {
        "resolution": s.get("resolution", "Original"),
        "bitrate": str(s.get("bitrate", "8M")),
        "preset": s.get("preset", "Balanced"),
        "codec": s.get("codec", "h264_nvenc"),
    }
    if out["resolution"] not in RESOLUTIONS:
        raise ValueError(f"unsupported resolution: {out['resolution']!r}")
    if out["preset"] not in PRESETS:
        raise ValueError(f"unsupported preset: {out['preset']!r}")
    if out["codec"] not in CODECS:
        raise ValueError(f"unsupported codec: {out['codec']!r}")
    if not BITRATE_RE.match(out["bitrate"]):
        raise ValueError("bitrate must look like 8M or 4500k")
    return out


def build_ffmpeg_cmd(src, dst, settings, hwaccel=True, legacy_presets=False):
    s = validate_settings(settings)
    nvenc = s["codec"].endswith("_nvenc")
    cmd = [ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "warning", "-nostats", "-progress", "pipe:1"]
    if nvenc and hwaccel:
        cmd += ["-hwaccel", "cuda"]          # NVDEC hardware decode
    cmd += ["-i", str(src)]
    height = RESOLUTIONS[s["resolution"]]
    if height:
        cmd += ["-vf", f"scale=-2:{height}"]
    cmd += ["-c:v", s["codec"]]
    if nvenc:
        table = NVENC_LEGACY_PRESETS if legacy_presets else NVENC_PRESETS
        cmd += ["-preset", table[s["preset"]]]
    else:
        cmd += ["-preset", X264_PRESETS[s["preset"]]]
    num, unit = int(s["bitrate"][:-1]), s["bitrate"][-1]
    cmd += ["-b:v", s["bitrate"], "-maxrate", f"{int(num * 1.5)}{unit}", "-bufsize", f"{num * 2}{unit}"]
    cmd += ["-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(dst)]
    return cmd


def nvenc_available(codec="h264_nvenc"):
    """True only if a real 0.2 s NVENC encode succeeds (driver + GPU + FFmpeg build)."""
    if not shutil.which(ffmpeg_bin()):
        return False
    try:
        r = subprocess.run(
            [ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
             "color=c=black:s=256x256:d=0.2", "-c:v", codec, "-f", "null", "-"],
            capture_output=True, timeout=30)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def probe_duration(path):
    try:
        r = subprocess.run(
            [ffprobe_bin(), "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, timeout=30)
        return float(r.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def run_ffmpeg(cmd, duration, on_progress=None, on_log=None, cancel_event=None):
    """
    Run FFmpeg, parsing its `-progress pipe:1` stream.
    on_progress(percent|None, fps|None, speed|None, eta_seconds|None)
    Returns (returncode, last_stderr_lines, cancelled).
    """
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, bufsize=1, errors="replace")
    err_tail = deque(maxlen=30)

    def pump_stderr():
        for line in proc.stderr:
            line = line.rstrip()
            if line:
                err_tail.append(line)
                if on_log:
                    on_log(line)

    threading.Thread(target=pump_stderr, daemon=True).start()
    info, cancelled = {}, False
    for raw in proc.stdout:
        if cancel_event is not None and cancel_event.is_set():
            cancelled = True
            proc.terminate()
            break
        key, _, val = raw.strip().partition("=")
        info[key] = val
        if key != "progress":
            continue
        try:
            t = int(info.get("out_time_us") or info.get("out_time_ms") or 0) / 1e6
        except ValueError:
            t = 0.0
        pct = min(100.0, t / duration * 100) if duration else None
        try:
            fps = float(info.get("fps", "")) if info.get("fps") else None
        except ValueError:
            fps = None
        try:
            speed = float(info.get("speed", "").rstrip("x"))
        except ValueError:
            speed = None
        eta = (duration - t) / speed if duration and speed else None
        if pct is not None and info.get("progress") == "end":
            pct = 100.0
        if on_progress:
            on_progress(pct, fps, speed, eta)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()
    return proc.returncode, list(err_tail), cancelled
