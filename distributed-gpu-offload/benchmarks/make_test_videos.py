#!/usr/bin/env python3
"""Generate synthetic test clips of different sizes/resolutions (needs FFmpeg):  python benchmarks/make_test_videos.py"""
import subprocess
import sys
from pathlib import Path

out = Path(__file__).resolve().parent.parent / "samples"
out.mkdir(exist_ok=True)
# name, resolution, seconds, bitrate  -> small / medium / large input files
CLIPS = [("clip_720p_30s", "1280x720", 30, "6M"), ("clip_1080p_60s", "1920x1080", 60, "15M"),
         ("clip_1440p_90s", "2560x1440", 90, "30M"), ("clip_4k_60s", "3840x2160", 60, "50M")]
for name, size, secs, br in CLIPS:
    dst = out / f"{name}.mp4"
    if dst.exists():
        print("exists:", dst)
        continue
    print("generating", dst)
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30",
                        "-f", "lavfi", "-i", "sine=frequency=440", "-t", str(secs), "-c:v", "libx264", "-preset", "veryfast",
                        "-b:v", br, "-minrate", br, "-maxrate", br, "-bufsize", "2M", "-c:a", "aac", "-shortest", str(dst)])
    if r.returncode:
        sys.exit("ffmpeg failed - is it installed and on PATH?")
print("Done ->", out)
