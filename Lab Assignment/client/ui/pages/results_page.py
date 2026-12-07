"""Results dashboard: metrics, graphs, confusion matrix, report and ZIP download."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from PySide6.QtCore import QUrl, Qt
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from client.ui.pages.base import BasePage
from client.workers.workers import DownloadWorker, TaskWorker
from shared.training.reporting import build_report_html
from shared.ui import theme
from shared.ui.widgets import Badge, Card, ChartWidget, KeyValueRow, StatCard
from shared.utils.archives import safe_extract_zip
from shared.utils.paths import human_duration


class ResultsPage(BasePage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Results",
            "Measured accuracy, loss, confusion matrix and reports from completed training jobs.",
        )
        self.job: dict | None = None
        self.result_dir: Path | None = None
        self._download_worker = None
        self._jobs_worker = None

        self.download_button = QPushButton("Download results ZIP")
        self.download_button.setProperty("variant", "primary")
        self.download_button.setEnabled(False)
        self.download_button.clicked.connect(self.download_results)
        self.header.add_action(self.download_button)
        self.export_button = QPushButton("Export report")
        self.export_button.setProperty("variant", "chip")
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self.export_report)
        self.header.add_action(self.export_button)
        self.open_button = QPushButton("Open folder")
        self.open_button.setProperty("variant", "chip")
        self.open_button.setEnabled(False)
        self.open_button.clicked.connect(self.open_folder)
        self.header.add_action(self.open_button)

        self._build_selector()
        self._build_metrics()
        self._build_details()
        self.body.addStretch(1)

    # ------------------------------------------------------------------- build
    def _build_selector(self) -> None:
        card = Card("Completed job")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.job_combo = QComboBox()
        self.job_combo.setMinimumWidth(320)
        row.addWidget(self.job_combo, 1)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_jobs)
        row.addWidget(refresh)
        load = QPushButton("Load results")
        load.setProperty("variant", "primary")
        load.clicked.connect(self.load_selected)
        row.addWidget(load)
        card.body().addLayout(row)
        self.hint = QLabel("Select a completed job to view its results.")
        self.hint.setProperty("role", "hint")
        self.hint.setWordWrap(True)
        card.body().addWidget(self.hint)

        progress_row = QHBoxLayout()
        self.download_progress = QProgressBar()
        self.download_progress.setRange(0, 100)
        self.download_progress.setValue(0)
        self.download_progress.setProperty("thin", "true")
        self.download_progress.setVisible(False)
        progress_row.addWidget(self.download_progress, 1)
        card.body().addLayout(progress_row)
        self.body.addWidget(card)

    def _build_metrics(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(14)
        self.test_acc_stat = StatCard("Test accuracy", "—", "Held-out split", "success", "check")
        self.val_acc_stat = StatCard("Best validation", "—", "Highest val accuracy", "primary", "training")
        self.loss_stat = StatCard("Test loss", "—", "Cross entropy", "accent", "results")
        self.time_stat = StatCard("Training time", "—", "Wall clock", "primary", "history")
        for card in (self.test_acc_stat, self.val_acc_stat, self.loss_stat, self.time_stat):
            row.addWidget(card, 1)
        self.body.addLayout(row)

    def _build_details(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        charts = Card("Training curves")
        self.accuracy_chart = ChartWidget("Accuracy vs epoch", "epoch", "%", percent=True)
        self.loss_chart = ChartWidget("Loss vs epoch", "epoch", "loss")
        charts.body().addWidget(self.accuracy_chart)
        charts.body().addWidget(self.loss_chart)
        row.addWidget(charts, 3)

        side = QVBoxLayout()
        side.setSpacing(16)
        details = Card("Run details")
        self.detail_rows = {
            "device": KeyValueRow("Device used", "—"),
            "gpu": KeyValueRow("GPU", "—"),
            "params": KeyValueRow("Parameters", "—"),
            "epochs": KeyValueRow("Epochs completed", "—"),
            "throughput": KeyValueRow("Test throughput", "—"),
            "dataset": KeyValueRow("Dataset", "—"),
            "classes": KeyValueRow("Classes", "—"),
            "transfer": KeyValueRow("Dataset transfer", "—"),
            "torch": KeyValueRow("PyTorch", "—"),
        }
        for row_widget in self.detail_rows.values():
            details.body().addWidget(row_widget)
        side.addWidget(details)
        self.status_badge = Badge("NO RESULTS", "neutral")
        details.body().addWidget(self.status_badge)
        row.addLayout(side, 2)
        self.body.addLayout(row)

        matrix_card = Card("Confusion matrix (test set)")
        self.matrix_table = QTableWidget(0, 0)
        self.matrix_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.matrix_table.verticalHeader().setVisible(True)
        self.matrix_table.setMinimumHeight(220)
        matrix_card.body().addWidget(self.matrix_table)
        self.matrix_hint = QLabel("Load a completed job to see the confusion matrix.")
        self.matrix_hint.setProperty("role", "hint")
        matrix_card.body().addWidget(self.matrix_hint)
        self.body.addWidget(matrix_card)

        report_card = Card("Classification report")
        self.report_view = QPlainTextEdit()
        self.report_view.setReadOnly(True)
        self.report_view.setMinimumHeight(190)
        self.report_view.setStyleSheet(
            "QPlainTextEdit { font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 12px; }"
        )
        report_card.body().addWidget(self.report_view)
        self.artifact_label = QLabel("")
        self.artifact_label.setProperty("role", "hint")
        self.artifact_label.setWordWrap(True)
        report_card.body().addWidget(self.artifact_label)
        self.body.addWidget(report_card)

    # ------------------------------------------------------------------ loading
    def on_show(self) -> None:
        if self.window.online:
            self.refresh_jobs()

    def on_server_connected(self) -> None:
        self.refresh_jobs()

    def refresh_jobs(self) -> None:
        api = self.window.api if self.window.online else None
        if api is None:
            self.hint.setText("Connect to a server to list its completed jobs.")
            return
        if self._jobs_worker is not None and self._jobs_worker.isRunning():
            return
        worker = TaskWorker(api.list_jobs)
        worker.done.connect(self._populate_combo)
        worker.failed.connect(lambda message: self.hint.setText(f"Cannot load jobs: {message}"))
        self._jobs_worker = worker
        worker.start()

    def _populate_combo(self, jobs: list) -> None:
        current = self.job_combo.currentData()
        self.job_combo.clear()
        completed = [j for j in jobs if j.get("status") == "completed"]
        for job in completed:
            metrics = job.get("metrics") or {}
            accuracy = metrics.get("test_accuracy")
            label = (
                f"{job.get('name', 'job')} · {job.get('id', '')[:8]} · "
                f"{'%.2f%%' % (float(accuracy) * 100) if accuracy is not None else 'no accuracy'} · "
                f"{job.get('device_used', 'cpu')}"
            )
            self.job_combo.addItem(label, job.get("id"))
        if current:
            index = self.job_combo.findData(current)
            if index >= 0:
                self.job_combo.setCurrentIndex(index)
        self.hint.setText(
            f"{len(completed)} completed job(s) available."
            if completed
            else "No completed jobs yet. Run a training job first."
        )

    def load_selected(self) -> None:
        job_id = self.job_combo.currentData()
        if not job_id:
            self.window.toast_message("No completed job selected.", "warning")
            return
        api = self.window.require_api()
        if api is None:
            return
        worker = TaskWorker(api.get_job, job_id)
        worker.done.connect(lambda job: self._apply_job(job, None))
        worker.failed.connect(lambda message: self.window.toast_message(message, "danger"))
        self._load_worker = worker
        worker.start()

    def show_job(self, job_id: str) -> None:
        index = self.job_combo.findData(job_id)
        if index >= 0:
            self.job_combo.setCurrentIndex(index)
        self.load_selected()

    def note_job_update(self, job: dict) -> None:
        if job.get("status") == "completed" and self.job and job.get("id") == self.job.get("id"):
            self._apply_job(job, self.result_dir)

    def on_job_completed(self, job: dict, artifacts: dict | None, job_id: str | None) -> None:
        if self.window.online:
            self.refresh_jobs()
        if artifacts:
            self._apply_job(job, Path(artifacts.get("report_html", "")).parent if artifacts.get("report_html") else None)
            self._enable_local_artifacts(artifacts)
            self.open_button.setEnabled(True)
        else:
            index = self.job_combo.findData(job.get("id"))
            if index >= 0:
                self.job_combo.setCurrentIndex(index)
            self._apply_job(job, None)

    # ------------------------------------------------------------------ display
    def _apply_job(self, job: dict, directory: Path | None) -> None:
        if not job:
            return
        self.job = job
        self.result_dir = directory
        metrics = job.get("metrics") or {}
        config = job.get("config") or {}
        hardware = job.get("hardware") or {}
        test_accuracy = metrics.get("test_accuracy")
        val_accuracy = metrics.get("best_val_accuracy", metrics.get("val_accuracy"))
        self.test_acc_stat.set_value(
            f"{float(test_accuracy) * 100:.2f}%" if test_accuracy is not None else "—",
            f"{metrics.get('test_samples', 0)} test images",
        )
        self.val_acc_stat.set_value(
            f"{float(val_accuracy) * 100:.2f}%" if val_accuracy is not None else "—",
            f"best epoch {metrics.get('best_epoch', '—')}",
        )
        self.loss_stat.set_value(
            f"{float(metrics.get('test_loss', 0)):.4f}",
            f"final train loss {float(metrics.get('final_train_loss', 0)):.4f}",
        )
        training_seconds = float(metrics.get("training_seconds", 0) or 0)
        testing_seconds = float(metrics.get("testing_seconds", 0) or 0)
        self.time_stat.set_value(
            human_duration(training_seconds), f"test pass {testing_seconds:.1f}s"
        )
        self.detail_rows["device"].set_value(str(job.get("device_used", "cpu")).upper())
        self.detail_rows["gpu"].set_value(metrics.get("gpu_name") or hardware.get("gpu_name") or "not used")
        params = metrics.get("parameters")
        self.detail_rows["params"].set_value(f"{int(params):,}" if params else "—")
        self.detail_rows["epochs"].set_value(
            f"{metrics.get('epochs_completed', len(job.get('history') or []))} / {config.get('epochs', '—')}"
        )
        throughput = metrics.get("images_per_second")
        self.detail_rows["throughput"].set_value(f"{float(throughput):.1f} img/s" if throughput else "—")
        self.detail_rows["dataset"].set_value(job.get("dataset_name", "—"))
        self.detail_rows["classes"].set_value(str(len(job.get("class_names") or [])))
        transfer_seconds = float(metrics.get("transfer_seconds", 0) or 0)
        self.detail_rows["transfer"].set_value(
            human_duration(transfer_seconds) if transfer_seconds else "local dataset"
        )
        self.detail_rows["torch"].set_value(
            f"{metrics.get('torch_version', '—')} · CUDA {metrics.get('cuda_build', '') or 'n/a'}"
        )
        if str(job.get("status")) == "completed":
            self.status_badge.set_status("COMPLETED", "success")
        else:
            self.status_badge.set_status(str(job.get("status", "unknown")).upper(), "warning")
        if job.get("metrics") is not None:
            self.download_button.setEnabled(bool(job.get("results_available")))
        self._update_charts(job.get("history") or [])
        self._update_matrix(metrics.get("confusion_matrix") or [], job.get("class_names") or [])
        report = job.get("classification_report_text") or metrics.get("classification_report_text")
        if not report and self.result_dir:
            report = self._report_from_dir(self.result_dir)
        self.report_view.setPlainText(report or "No classification report available yet.")
        self.export_button.setEnabled(True)
        if self.result_dir:
            self.artifact_label.setText(f"Artifacts: {self.result_dir}")
            self.open_button.setEnabled(True)
        else:
            self.artifact_label.setText(
                "Download the results ZIP to obtain the trained model, HTML/Markdown reports and graphs."
            )
            self.open_button.setEnabled(False)

    def _report_from_dir(self, directory: Path) -> str:
        report_path = Path(directory) / "classification_report.txt"
        if report_path.exists():
            return report_path.read_text(encoding="utf-8", errors="replace")
        metrics_path = Path(directory) / "metrics.json"
        if metrics_path.exists():
            try:
                payload = json.loads(metrics_path.read_text(encoding="utf-8"))
                return payload.get("metrics", {}).get("classification_report_text", "")
            except Exception:
                return ""
        return ""

    def _update_charts(self, history: list) -> None:
        if not history:
            return
        epochs = [row["epoch"] for row in history]
        self.accuracy_chart.set_series(
            [
                {
                    "label": "Train",
                    "color": theme.palette()["primary"],
                    "points": list(zip(epochs, [row["train_accuracy"] * 100 for row in history])),
                },
                {
                    "label": "Validation",
                    "color": theme.palette()["accent"],
                    "points": list(zip(epochs, [row["val_accuracy"] * 100 for row in history])),
                },
            ]
        )
        self.loss_chart.set_series(
            [
                {
                    "label": "Train",
                    "color": theme.palette()["primary"],
                    "points": list(zip(epochs, [row["train_loss"] for row in history])),
                },
                {
                    "label": "Validation",
                    "color": theme.palette()["success"],
                    "points": list(zip(epochs, [row["val_loss"] for row in history])),
                },
            ]
        )

    def _update_matrix(self, matrix: list, class_names: list) -> None:
        if not matrix or not class_names:
            self.matrix_table.clear()
            self.matrix_table.setRowCount(0)
            self.matrix_table.setColumnCount(0)
            self.matrix_hint.setText("Confusion matrix is available after the job completes.")
            return
        shown = min(len(class_names), 15)
        self.matrix_table.setRowCount(shown)
        self.matrix_table.setColumnCount(shown)
        self.matrix_table.setHorizontalHeaderLabels([str(c)[:10] for c in class_names[:shown]])
        self.matrix_table.setVerticalHeaderLabels([str(c)[:10] for c in class_names[:shown]])
        maximum = max(max(row) for row in matrix) if matrix else 1
        for row_index in range(shown):
            for column_index in range(shown):
                try:
                    value = int(matrix[row_index][column_index])
                except (IndexError, TypeError, ValueError):
                    value = 0
                item = QTableWidgetItem(str(value))
                item.setTextAlignment(Qt.AlignCenter)
                if value and maximum:
                    intensity = min(1.0, value / maximum)
                    base = theme.color("primary")
                    item.setBackground(
                        base.lighter(int(100 + 120 * (1 - intensity)))
                        if theme.theme_name() == "light"
                        else base.darker(int(100 + 120 * (1 - intensity)))
                    )
                self.matrix_table.setItem(row_index, column_index, item)
        self.matrix_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.matrix_hint.setText(
            f"Rows = actual, columns = predicted."
            + (f" Showing the first {shown} of {len(class_names)} classes." if len(class_names) > shown else "")
        )

    # ------------------------------------------------------------------ actions
    def download_results(self) -> None:
        api = self.window.require_api()
        if api is None or not self.job:
            return
        job_id = self.job.get("id")
        if not job_id:
            return
        destination = self.window.settings.downloads_dir / f"gpushare_{job_id[:8]}_results.zip"
        self.download_progress.setVisible(True)
        self.download_progress.setValue(0)
        worker = DownloadWorker(api, job_id, destination)
        worker.progress.connect(self._on_download_progress)
        worker.completed.connect(self._on_download_done)
        worker.failed.connect(self._on_download_failed)
        self._download_worker = worker
        worker.start()
        self.window.toast_message("Downloading results package…", "info")

    def _on_download_progress(self, received: int, total: int) -> None:
        percent = int(received / total * 100) if total else 0
        self.download_progress.setValue(percent)

    def _on_download_done(self, path: str) -> None:
        self.download_progress.setValue(100)
        archive = Path(path)
        extract_dir = archive.with_suffix("")
        try:
            if extract_dir.exists():
                shutil.rmtree(extract_dir, ignore_errors=True)
            safe_extract_zip(archive, extract_dir)
            self.result_dir = extract_dir
            self.artifact_label.setText(
                f"Extracted to {extract_dir} — contains model.pth, reports, graphs and metrics."
            )
            self.open_button.setEnabled(True)
            report = self._report_from_dir(extract_dir)
            if report:
                self.report_view.setPlainText(report)
            self.window.toast_message(
                f"Results downloaded and verified ({self._size_text(archive)})", "success", 7000
            )
        except Exception as exc:
            self.window.toast_message(f"Results downloaded but extraction failed: {exc}", "danger", 9000)

    def _on_download_failed(self, message: str) -> None:
        self.download_progress.setVisible(False)
        self.window.toast_message(f"Download failed: {message}", "danger", 8000)

    def _size_text(self, path: Path) -> str:
        try:
            return f"{path.stat().st_size / 1024**2:.1f} MB"
        except OSError:
            return "unknown size"

    def open_folder(self) -> None:
        if self.result_dir and Path(self.result_dir).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.result_dir)))

    def export_report(self) -> None:
        if not self.job:
            self.window.toast_message("Load a job first.", "warning")
            return
        job = self.job
        metrics = job.get("metrics") or {}
        meta = {
            "job_id": job.get("id", ""),
            "job_name": job.get("name", "training-run"),
            "experiment_mode": job.get("experiment_mode", ""),
            "config": job.get("config") or {},
            "dataset": {
                "name": job.get("dataset_name", ""),
                "classes": job.get("class_names", []),
                "total_images": self.window.last_submission.get("dataset_images", 0),
                "train_count": self.window.analysis.get("train_count", 0) if self.window.analysis else 0,
                "val_count": self.window.analysis.get("val_count", 0) if self.window.analysis else 0,
                "test_count": self.window.analysis.get("test_count", 0) if self.window.analysis else 0,
            },
            "hardware": {
                "device_in_use": job.get("device_used", "cpu"),
                "gpu_name": metrics.get("gpu_name", ""),
                "torch_version": metrics.get("torch_version", ""),
                "cuda_build": metrics.get("cuda_build", ""),
                "cpu_model": "",
            },
            "metrics": metrics,
            "history": job.get("history") or [],
            "transfer_seconds": metrics.get("transfer_seconds", 0),
        }
        default_name = f"GPUShare_{job.get('name', 'report').replace(' ', '_')}_{job.get('id', '')[:8]}.html"
        target, _ = QFileDialog.getSaveFileName(
            self, "Export report", str(self.window.settings.downloads_dir / default_name), "HTML (*.html)"
        )
        if not target:
            return
        try:
            graphs = []
            if self.result_dir:
                graphs_dir = Path(self.result_dir) / "graphs"
                if graphs_dir.exists():
                    graphs = [str(p) for p in sorted(graphs_dir.glob("*.png"))]
            html = build_report_html(meta, graphs)
            Path(target).write_text(html, encoding="utf-8")
            self.window.toast_message(f"Report exported to {target}", "success")
        except Exception as exc:
            self.window.toast_message(f"Export failed: {exc}", "danger")

    def _enable_local_artifacts(self, artifacts: dict) -> None:
        report = artifacts.get("report_html")
        if report and Path(report).exists():
            self.artifact_label.setText(f"Local artifacts: {Path(report).parent}")
            self.result_dir = Path(report).parent
            self.download_button.setEnabled(False)
