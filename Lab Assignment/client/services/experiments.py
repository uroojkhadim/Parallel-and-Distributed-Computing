"""Experiment bookkeeping for the PDP CPU vs GPU comparison.

Only values reported by an actual run are stored; nothing is estimated.
"""

from __future__ import annotations

import csv
import json
import time
import uuid
from pathlib import Path

from shared.utils.paths import config_dir

MODE_LABELS = {
    "A": "A · Client CPU (local training)",
    "B": "B · Server CPU (remote)",
    "C": "C · Server GPU (remote)",
    "D": "D · Remote GPU via LAN (full system)",
}

FIELDS = [
    "id",
    "timestamp",
    "mode",
    "mode_label",
    "job_id",
    "job_name",
    "dataset",
    "dataset_images",
    "classes",
    "model",
    "epochs",
    "batch_size",
    "image_size",
    "device",
    "gpu_name",
    "training_seconds",
    "testing_seconds",
    "total_seconds",
    "transfer_seconds",
    "transfer_speed_mbps",
    "test_accuracy",
    "val_accuracy",
    "test_loss",
    "peak_cpu_percent",
    "peak_gpu_percent",
    "peak_ram_percent",
    "images_per_second",
    "notes",
]


class ExperimentStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else config_dir() / "experiments.json"
        self._records: list[dict] = self._load()

    def _load(self) -> list[dict]:
        if self.path.exists():
            try:
                payload = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(payload, list):
                    return payload
            except Exception:
                pass
        return []

    def _save(self) -> None:
        self.path.write_text(json.dumps(self._records, indent=2), encoding="utf-8")

    def records(self) -> list[dict]:
        return list(self._records)

    def add(self, record: dict) -> dict:
        entry = {field: record.get(field, "") for field in FIELDS}
        entry["id"] = record.get("id") or uuid.uuid4().hex[:12]
        entry["timestamp"] = record.get("timestamp") or time.strftime("%Y-%m-%d %H:%M:%S")
        entry["mode_label"] = MODE_LABELS.get(str(entry.get("mode", "")).upper(), str(entry.get("mode", "")))
        self._records.append(entry)
        self._save()
        return entry

    def remove(self, record_id: str) -> None:
        self._records = [r for r in self._records if r.get("id") != record_id]
        self._save()

    def clear(self) -> None:
        self._records = []
        self._save()

    # ------------------------------------------------------------------ exports
    def export_csv(self, destination: Path) -> Path:
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with open(destination, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            for record in self._records:
                writer.writerow({field: record.get(field, "") for field in FIELDS})
        return destination

    def export_html(self, destination: Path) -> Path:
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        for record in self._records:
            rows.append(
                "<tr>"
                + "".join(
                    f"<td>{_cell(record.get(field, ''))}</td>"
                    for field in (
                        "timestamp",
                        "mode",
                        "job_name",
                        "dataset",
                        "device",
                        "training_seconds",
                        "transfer_seconds",
                        "transfer_speed_mbps",
                        "test_accuracy",
                        "test_loss",
                        "peak_cpu_percent",
                        "peak_gpu_percent",
                        "peak_ram_percent",
                    )
                )
                + "</tr>"
            )
        headers = [
            "Timestamp", "Mode", "Job", "Dataset", "Device", "Train (s)", "Transfer (s)",
            "Transfer (MB/s)", "Test accuracy", "Test loss", "Peak CPU %", "Peak GPU %", "Peak RAM %",
        ]
        html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"/>
<title>GPUShare — CPU vs GPU Comparison</title>
<style>
 body {{ font-family:'Segoe UI',system-ui,sans-serif; background:#f4f7fb; color:#0f172a; margin:0; }}
 .wrap {{ max-width:1180px; margin:0 auto; padding:32px 24px 64px; }}
 header {{ background:linear-gradient(135deg,#1d4ed8,#06b6d4); color:#fff; padding:26px 30px;
           border-radius:16px; box-shadow:0 12px 32px rgba(29,78,216,.22); }}
 h1 {{ margin:0 0 6px; font-size:24px; }} p {{ margin:0; opacity:.9; }}
 table {{ width:100%; border-collapse:collapse; background:#fff; border:1px solid #e2e8f0;
          border-radius:12px; overflow:hidden; margin-top:24px; }}
 th,td {{ padding:9px 11px; font-size:12px; text-align:left; border-bottom:1px solid #eef2f7; }}
 th {{ background:#f8fafc; color:#475569; text-transform:uppercase; letter-spacing:.05em; font-size:11px; }}
 tr:hover td {{ background:#f8fbff; }}
 .note {{ margin-top:18px; color:#64748b; font-size:12px; }}
</style></head><body><div class="wrap">
<header><h1>GPUShare — CPU vs GPU Experiment Report</h1>
<p>Generated {time.strftime('%Y-%m-%d %H:%M')} · {len(self._records)} recorded run(s)</p></header>
<table><tr>{''.join(f'<th>{h}</th>' for h in headers)}</tr>{''.join(rows)}</table>
<p class="note">Every value above was measured during a real training run on the machine shown by the
"Device" column. Modes: A = client CPU, B = server CPU, C = server GPU, D = remote GPU through the LAN system.</p>
</div></body></html>"""
        destination.write_text(html, encoding="utf-8")
        return destination


def _cell(value) -> str:
    if isinstance(value, float):
        if value == 0.0:
            return "0"
        if 0 < value <= 1:
            return f"{value * 100:.2f}%"
        return f"{value:.2f}"
    return "" if value is None else str(value)
