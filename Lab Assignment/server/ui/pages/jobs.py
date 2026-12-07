"""Server job queue: queued, active, completed and failed jobs with controls."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from server.ui.pages.base import ServerPage
from shared.ui import theme
from shared.ui.widgets import Card, LogView, status_tone
from shared.utils.paths import human_duration

FILTERS = [
    ("All jobs", None),
    ("Queued", {"queued"}),
    ("Active", {"running", "preparing", "paused"}),
    ("Completed", {"completed"}),
    ("Failed / cancelled", {"failed", "cancelled"}),
]


class ServerJobsPage(ServerPage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Jobs & queue",
            "Incoming jobs, their queue position, live progress and the full training log.",
        )
        self.jobs: list[dict] = []
        self._last_refresh = 0.0

        refresh = QPushButton("Refresh")
        refresh.setProperty("variant", "chip")
        refresh.clicked.connect(self.refresh)
        self.header.add_action(refresh)

        card = Card("Job queue")
        controls = QHBoxLayout()
        controls.addWidget(QLabel("Show"))
        self.filter_combo = QComboBox()
        for label, _ in FILTERS:
            self.filter_combo.addItem(label)
        self.filter_combo.currentIndexChanged.connect(lambda _: self._populate())
        controls.addWidget(self.filter_combo)
        controls.addStretch(1)
        for label, action, variant in (
            ("Pause", "pause", "chip"),
            ("Resume", "resume", "chip"),
            ("Cancel", "cancel", "danger"),
            ("Delete", "delete", "danger"),
        ):
            button = QPushButton(label)
            button.setProperty("variant", variant)
            button.clicked.connect(lambda _=False, a=action: self._action(a))
            controls.addWidget(button)
        open_folder = QPushButton("Open job folder")
        open_folder.setProperty("variant", "chip")
        open_folder.clicked.connect(self._open_folder)
        controls.addWidget(open_folder)
        card.body().addLayout(controls)

        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Job", "Status", "Mode", "Device", "Progress", "Test acc", "Created", "ID"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setMinimumHeight(260)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, 8):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._show_selected_log)
        card.body().addWidget(self.table)
        self.body.addWidget(card)

        log_card = Card("Selected job log")
        self.log_view = LogView()
        self.log_view.setMinimumHeight(220)
        log_card.body().addWidget(self.log_view)
        self.body.addWidget(log_card)
        self.body.addStretch(1)

    # ------------------------------------------------------------------ refresh
    def on_show(self) -> None:
        self.refresh()

    def refresh_if_needed(self) -> None:
        if time.time() - self._last_refresh >= 1.4:
            self.refresh()

    def refresh(self) -> None:
        self._last_refresh = time.time()
        selected = self._selected_id()
        self.jobs = self.window.manager.list_jobs()
        self._populate(selected)

    def _populate(self, keep_id: str | None = None) -> None:
        filter_index = self.filter_combo.currentIndex()
        allowed = FILTERS[filter_index][1]
        jobs = [j for j in self.jobs if allowed is None or j.get("status") in allowed]
        self.table.setRowCount(0)
        selected_row = -1
        for job in jobs:
            row = self.table.rowCount()
            self.table.insertRow(row)
            progress = job.get("progress") or {}
            metrics = job.get("metrics") or {}
            accuracy = metrics.get("test_accuracy")
            status = str(job.get("status", ""))
            values = [
                job.get("name", "—"),
                status + (f" (queued #{job.get('queue_position')})" if job.get("queue_position") else ""),
                job.get("experiment_mode", "—"),
                job.get("device_used", "—"),
                f"{float(progress.get('percent', 0)):.0f}%",
                f"{float(accuracy) * 100:.2f}%" if accuracy is not None else "—",
                job.get("created_at", "—"),
                job.get("id", "")[:8],
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 7:
                    item.setData(0x0100, job.get("id", ""))
                if column == 1:
                    tone = status_tone(status)
                    item.setForeground(
                        theme.color(
                            {"success": "success", "danger": "danger", "info": "primary", "warning": "warning"}.get(
                                tone, "muted"
                            )
                        )
                    )
                self.table.setItem(row, column, item)
            if keep_id and job.get("id") == keep_id:
                selected_row = row
        if selected_row >= 0:
            self.table.selectRow(selected_row)
        self._show_selected_log()

    def _selected_id(self) -> str | None:
        model = self.table.selectionModel()
        rows = model.selectedRows() if model else []
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 7)
        return item.data(0x0100) if item else None

    def _selection_row(self) -> int:
        model = self.table.selectionModel()
        rows = model.selectedRows() if model else []
        return rows[0].row() if rows else -1

    def _show_selected_log(self) -> None:
        job_id = self._selected_id()
        if not job_id:
            self.log_view.setPlainText("Select a job to inspect its log.")
            return
        record = self.window.manager.get(job_id)
        if record is None:
            return
        snapshot = record.snapshot()
        progress = snapshot.get("progress") or {}
        metrics = snapshot.get("metrics") or {}
        header = [
            f"Job: {snapshot.get('name')} ({job_id[:8]})",
            f"Status: {snapshot.get('status')} · mode {snapshot.get('experiment_mode')} · "
            f"device {snapshot.get('device_used')}",
            f"Dataset: {snapshot.get('dataset_name')} · classes: {len(snapshot.get('class_names') or [])}",
            f"Progress: epoch {progress.get('epoch', 0)}/{progress.get('total_epochs', 0)} · "
            f"{float(progress.get('percent', 0)):.1f}% · elapsed "
            f"{human_duration(progress.get('elapsed_seconds', 0))}",
        ]
        if metrics.get("test_accuracy") is not None:
            header.append(
                f"Test accuracy: {float(metrics['test_accuracy']) * 100:.2f}% · "
                f"training {float(metrics.get('training_seconds', 0)):.1f}s"
            )
        if snapshot.get("error"):
            header.append(f"Error: {snapshot['error']}")
        header.append("-" * 70)
        self.log_view.set_lines(header + (snapshot.get("logs") or []))

    # ------------------------------------------------------------------ actions
    def _action(self, action: str) -> None:
        job_id = self._selected_id()
        if not job_id:
            self.window.toast_message("Select a job first.", "warning")
            return
        if action == "delete":
            answer = QMessageBox.question(
                self,
                "Delete job",
                "Delete this job and all of its results from the server?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if answer != QMessageBox.Yes:
                return
            if not self.window.manager.remove(job_id):
                self.window.toast_message("Running jobs cannot be deleted — cancel first.", "warning")
            else:
                self.window.toast_message("Job deleted.", "success")
            self.refresh()
            return
        ok, message = self.window.manager.control(job_id, action)
        self.window.toast_message(message, "info" if ok else "warning")
        self.refresh()

    def _open_folder(self) -> None:
        job_id = self._selected_id()
        if not job_id:
            return
        path = Path(self.window.manager.jobs_dir) / job_id
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
