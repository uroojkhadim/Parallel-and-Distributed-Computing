"""Graphs and human-readable training reports (Markdown + standalone HTML)."""

from __future__ import annotations

import base64
import io
import json
from datetime import datetime
from pathlib import Path
from typing import Any, Sequence

ACCENT = "#2563eb"
ACCENT_2 = "#06b6d4"
GREEN = "#10b981"
RED = "#ef4444"


def _plt():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def plot_history(history: Sequence[dict], output_dir: Path) -> list[str]:
    """Accuracy-vs-epoch and loss-vs-epoch charts. Returns written paths."""
    if not history:
        return []
    plt = _plt()
    output_dir.mkdir(parents=True, exist_ok=True)
    epochs = [h["epoch"] for h in history]
    written: list[str] = []

    fig, ax = plt.subplots(figsize=(7, 4), dpi=130)
    ax.plot(epochs, [h["train_accuracy"] * 100 for h in history], color=ACCENT, marker="o",
            linewidth=2, label="Training accuracy")
    ax.plot(epochs, [h["val_accuracy"] * 100 for h in history], color=ACCENT_2, marker="s",
            linewidth=2, label="Validation accuracy")
    ax.set_xlabel("Epoch")
    ax.set_ylabel("Accuracy (%)")
    ax.set_title("Accuracy vs Epoch")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    path = output_dir / "accuracy.png"
    fig.savefig(path)
    plt.close(fig)
    written.append(str(path))

    fig, ax = plt.subplots(figsize=(7, 4), dpi=130)
    ax.plot(epochs, [h["train_loss"] for h in history], color=ACCENT, marker="o",
            linewidth=2, label="Training loss")
    ax.plot(epochs, [h["val_loss"] for h in history], color=ACCENT_2, marker="s",
            linewidth=2, label="Validation loss")
    ax.set_xlabel("Epoch")
    ax.set_ylabel("Loss")
    ax.set_title("Loss vs Epoch")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    path = output_dir / "loss.png"
    fig.savefig(path)
    plt.close(fig)
    written.append(str(path))
    return written


def plot_confusion_matrix(matrix: Sequence[Sequence[int]], class_names: Sequence[str], path: Path) -> str | None:
    if not matrix:
        return None
    plt = _plt()
    import numpy as np

    data = np.array(matrix)
    fig, ax = plt.subplots(figsize=(max(4.5, len(class_names) * 0.7), max(4.0, len(class_names) * 0.6)), dpi=130)
    im = ax.imshow(data, cmap="Blues")
    ax.set_xticks(range(len(class_names)))
    ax.set_yticks(range(len(class_names)))
    ax.set_xticklabels(class_names, rotation=45, ha="right", fontsize=8)
    ax.set_yticklabels(class_names, fontsize=8)
    ax.set_xlabel("Predicted")
    ax.set_ylabel("Actual")
    ax.set_title("Confusion Matrix (test set)")
    threshold = data.max() / 2 if data.size else 0
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            ax.text(j, i, str(data[i, j]), ha="center", va="center", fontsize=8,
                    color="white" if data[i, j] > threshold else "#0f172a")
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return str(path)


def _fmt_pct(value: Any) -> str:
    try:
        return f"{float(value) * 100:.2f}%"
    except (TypeError, ValueError):
        return "-"


def build_report_markdown(meta: dict) -> str:
    metrics = meta.get("metrics", {})
    config = meta.get("config", {})
    dataset = meta.get("dataset", {})
    hardware = meta.get("hardware", {})
    lines = [
        "# GPUShare Training Report",
        "",
        f"**Job:** {meta.get('job_name', 'training-run')}  ",
        f"**Job ID:** `{meta.get('job_id', '-')}`  ",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  ",
        f"**Experiment mode:** {meta.get('experiment_mode', 'D')}  ",
        "",
        "## Configuration",
        "",
        "| Setting | Value |",
        "|---|---|",
    ]
    for key in (
        "model_name", "epochs", "batch_size", "learning_rate", "optimizer",
        "image_size", "val_split", "test_split", "seed", "num_workers",
        "early_stopping", "patience", "device",
    ):
        if key in config:
            lines.append(f"| {key} | {config[key]} |")
    lines += [
        "",
        "## Dataset",
        "",
        f"- Name: {dataset.get('name', '-')}",
        f"- Classes ({len(dataset.get('classes', []))}): {', '.join(dataset.get('classes', [])[:30])}",
        f"- Images: {dataset.get('total_images', 0)}",
        f"- Train / validation / test: {dataset.get('train_count', 0)} / "
        f"{dataset.get('val_count', 0)} / {dataset.get('test_count', 0)}",
        f"- Size: {dataset.get('size_bytes', 0) / (1024 * 1024):.1f} MB",
        "",
        "## Hardware",
        "",
        f"- Device used: **{hardware.get('device_in_use', 'cpu')}**",
        f"- CPU: {hardware.get('cpu_model', 'unknown')}",
        f"- GPU: {hardware.get('gpu_name', 'not available') or 'not available'}",
        f"- PyTorch: {hardware.get('torch_version', '-')} (CUDA {hardware.get('cuda_build', '-') or 'n/a'})",
        "",
        "## Results",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Training accuracy (final) | {_fmt_pct(metrics.get('final_train_accuracy'))} |",
        f"| Validation accuracy (best) | {_fmt_pct(metrics.get('best_val_accuracy'))} |",
        f"| Test accuracy | {_fmt_pct(metrics.get('test_accuracy'))} |",
        f"| Training loss (final) | {metrics.get('final_train_loss', 0):.4f} |",
        f"| Validation loss (final) | {metrics.get('final_val_loss', 0):.4f} |",
        f"| Test loss | {metrics.get('test_loss', 0):.4f} |",
        f"| Training time | {metrics.get('training_seconds', 0):.1f} s |",
        f"| Best-epoch evaluation time | {metrics.get('testing_seconds', 0):.2f} s |",
        f"| Dataset transfer time | {meta.get('transfer_seconds', 0):.1f} s |",
        f"| Images per second (test) | {metrics.get('images_per_second', 0):.1f} |",
        f"| Trainable parameters | {metrics.get('parameters', 0):,} |",
        "",
        "## Training history",
        "",
        "| Epoch | Train loss | Train acc | Val loss | Val acc | Seconds |",
        "|---|---|---|---|---|---|",
    ]
    for row in meta.get("history", []):
        lines.append(
            f"| {row['epoch']} | {row['train_loss']:.4f} | {_fmt_pct(row['train_accuracy'])} | "
            f"{row['val_loss']:.4f} | {_fmt_pct(row['val_accuracy'])} | {row.get('seconds', 0):.1f} |"
        )
    if metrics.get("classification_report_text"):
        lines += ["", "## Classification report (test set)", "", "```", metrics["classification_report_text"].strip(), "```"]
    lines += ["", "## Graphs", "", "![Accuracy vs Epoch](graphs/accuracy.png)", "", "![Loss vs Epoch](graphs/loss.png)", ""]
    if metrics.get("confusion_matrix"):
        lines += ["![Confusion matrix](graphs/confusion_matrix.png)", ""]
    if not meta.get("tests_disabled"):
        pass
    return "\n".join(lines)


def build_report_html(meta: dict, graph_paths: Sequence[str]) -> str:
    metrics = meta.get("metrics", {})
    config = meta.get("config", {})
    dataset = meta.get("dataset", {})
    hardware = meta.get("hardware", {})

    def img_tag(path: str) -> str:
        p = Path(path)
        if not p.exists():
            return ""
        data = base64.b64encode(p.read_bytes()).decode("ascii")
        return f'<img src="data:image/png;base64,{data}" alt="{p.stem}"/>'

    config_rows = "".join(
        f"<tr><td>{key}</td><td>{value}</td></tr>" for key, value in config.items()
    )
    history_rows = "".join(
        f"<tr><td>{r['epoch']}</td><td>{r['train_loss']:.4f}</td>"
        f"<td>{_fmt_pct(r['train_accuracy'])}</td><td>{r['val_loss']:.4f}</td>"
        f"<td>{_fmt_pct(r['val_accuracy'])}</td><td>{r.get('seconds', 0):.1f}s</td></tr>"
        for r in meta.get("history", [])
    )
    report_text = metrics.get("classification_report_text", "")
    graphs = "".join(img_tag(p) for p in graph_paths)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/>
<title>GPUShare Training Report</title>
<style>
  :root {{ color-scheme: light; }}
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; margin: 0; background: #f4f7fb; color: #0f172a; }}
  .wrap {{ max-width: 980px; margin: 0 auto; padding: 32px 24px 64px; }}
  header {{ background: linear-gradient(135deg, #1d4ed8, #06b6d4); color: #fff;
            padding: 28px 32px; border-radius: 16px; box-shadow: 0 12px 32px rgba(29,78,216,.25); }}
  header h1 {{ margin: 0 0 6px; font-size: 26px; letter-spacing: .2px; }}
  header p {{ margin: 0; opacity: .92; }}
  h2 {{ font-size: 18px; margin: 32px 0 12px; color: #1e3a8a; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin-top: 22px; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 12px; padding: 16px 18px; }}
  .card .label {{ font-size: 12px; text-transform: uppercase; letter-spacing: .08em; color: #64748b; }}
  .card .value {{ font-size: 22px; font-weight: 600; margin-top: 6px; color: #0f172a; }}
  table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 12px; overflow: hidden; border: 1px solid #e2e8f0; }}
  th, td {{ text-align: left; padding: 9px 12px; border-bottom: 1px solid #eef2f7; font-size: 13px; }}
  th {{ background: #f8fafc; color: #475569; font-weight: 600; }}
  pre {{ background: #0f172a; color: #e2e8f0; padding: 16px; border-radius: 12px; overflow: auto; font-size: 12px; }}
  img {{ max-width: 100%; border-radius: 12px; border: 1px solid #e2e8f0; margin: 8px 0; background: #fff; }}
  footer {{ margin-top: 40px; color: #64748b; font-size: 12px; }}
</style></head><body><div class="wrap">
<header>
  <h1>GPUShare Training Report</h1>
  <p>{meta.get('job_name', 'training-run')} &middot; job {meta.get('job_id', '-')} &middot;
     generated {datetime.now().strftime('%Y-%m-%d %H:%M')}</p>
</header>
<div class="cards">
  <div class="card"><div class="label">Test accuracy</div><div class="value">{_fmt_pct(metrics.get('test_accuracy'))}</div></div>
  <div class="card"><div class="label">Best val accuracy</div><div class="value">{_fmt_pct(metrics.get('best_val_accuracy'))}</div></div>
  <div class="card"><div class="label">Test loss</div><div class="value">{float(metrics.get('test_loss') or 0):.4f}</div></div>
  <div class="card"><div class="label">Training time</div><div class="value">{float(metrics.get('training_seconds') or 0):.1f}s</div></div>
  <div class="card"><div class="label">Device</div><div class="value">{hardware.get('device_in_use', 'cpu').upper()}</div></div>
</div>
<h2>Configuration</h2>
<table><tr><th>Setting</th><th>Value</th></tr>{config_rows}</table>
<h2>Dataset</h2>
<table>
  <tr><th>Name</th><td>{dataset.get('name', '-')}</td></tr>
  <tr><th>Classes</th><td>{len(dataset.get('classes', []))} ({', '.join(dataset.get('classes', [])[:20])})</td></tr>
  <tr><th>Images</th><td>{dataset.get('total_images', 0)}</td></tr>
  <tr><th>Split (train/val/test)</th><td>{dataset.get('train_count', 0)} / {dataset.get('val_count', 0)} / {dataset.get('test_count', 0)}</td></tr>
</table>
<h2>Hardware</h2>
<table>
  <tr><th>Execution device</th><td>{hardware.get('device_in_use', 'cpu')}</td></tr>
  <tr><th>CPU</th><td>{hardware.get('cpu_model', 'unknown')} &middot; {hardware.get('cpu_cores', '?')} cores</td></tr>
  <tr><th>GPU</th><td>{hardware.get('gpu_name', '') or 'not available'}</td></tr>
  <tr><th>PyTorch</th><td>{hardware.get('torch_version', '-')} &middot; CUDA {hardware.get('cuda_build', '') or 'n/a'}</td></tr>
</table>
<h2>Training history</h2>
<table><tr><th>Epoch</th><th>Train loss</th><th>Train acc</th><th>Val loss</th><th>Val acc</th><th>Time</th></tr>{history_rows}</table>
<h2>Graphs</h2>
{graphs}
<h2>Classification report (test set)</h2>
<pre>{report_text}</pre>
<footer>Generated by GPUShare {meta.get('app_version', '')} &middot; LAN-Based Remote AI Computing Platform</footer>
</div></body></html>"""


def write_reports(meta: dict, output_dir: Path, graph_paths: Sequence[str]) -> tuple[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    md_path = output_dir / "training_report.md"
    md_path.write_text(build_report_markdown(meta), encoding="utf-8")
    html_path = output_dir / "training_report.html"
    html_path.write_text(build_report_html(meta, graph_paths), encoding="utf-8")
    (output_dir / "metrics.json").write_text(json.dumps(meta, indent=2, default=str), encoding="utf-8")
    return str(md_path), str(html_path)
