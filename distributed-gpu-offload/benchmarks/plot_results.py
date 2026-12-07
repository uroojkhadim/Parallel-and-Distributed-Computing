#!/usr/bin/env python3
"""Turn benchmark.csv into report-ready charts (needs matplotlib):  python benchmarks/plot_results.py"""
import csv
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

res_dir = Path(__file__).resolve().parent / "results"
rows = list(csv.DictReader(open(res_dir / "benchmark.csv")))
if not rows:
    sys.exit("benchmark.csv is empty")
f = lambda v: float(v) if v not in ("", None) else 0.0
groups = defaultdict(list)
for r in rows:
    groups[f"{r['file']}\n{r['resolution']}"].append(r)
labels = list(groups)
mean = lambda key: [sum(f(r[key]) for r in groups[g]) / len(groups[g]) for g in labels]

fig, ax = plt.subplots(figsize=(max(7, len(labels) * 1.6), 4.5))
x = range(len(labels))
ax.bar([i - 0.2 for i in x], mean("local_s"), 0.4, label="Local (client)")
ax.bar([i + 0.2 for i in x], mean("remote_total_s"), 0.4, label="Remote (total incl. network)")
ax.set_xticks(list(x)); ax.set_xticklabels(labels, fontsize=8); ax.set_ylabel("seconds"); ax.legend()
ax.set_title("Local vs remote GPU offload - wall-clock time")
fig.tight_layout(); fig.savefig(res_dir / "time_comparison.png", dpi=150)

fig, ax = plt.subplots(figsize=(max(7, len(labels) * 1.6), 4.5))
bottom = [0] * len(labels)
for key, name in (("upload_s", "Upload"), ("server_render_s", "GPU render"), ("download_s", "Download")):
    vals = mean(key)
    ax.bar(list(x), vals, 0.6, bottom=bottom, label=name)
    bottom = [b + v for b, v in zip(bottom, vals)]
ax.set_xticks(list(x)); ax.set_xticklabels(labels, fontsize=8); ax.set_ylabel("seconds"); ax.legend()
ax.set_title("Remote pipeline breakdown")
fig.tight_layout(); fig.savefig(res_dir / "remote_breakdown.png", dpi=150)

fig, ax = plt.subplots(figsize=(max(7, len(labels) * 1.6), 4))
ax.bar(list(x), mean("speedup_total"), 0.5, color="#2fa572")
ax.axhline(1, color="grey", ls="--", lw=1)
ax.set_xticks(list(x)); ax.set_xticklabels(labels, fontsize=8); ax.set_ylabel("speed-up factor (x)")
ax.set_title("End-to-end speed-up (local time / remote time)")
fig.tight_layout(); fig.savefig(res_dir / "speedup.png", dpi=150)
print("Wrote time_comparison.png, remote_breakdown.png, speedup.png in", res_dir)
