"""Job history: server-side jobs plus locally trained (experiment A) runs."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from client.ui.pages.base import BasePage
from client.workers.workers import TaskWorker
from shared.ui import theme
from shared.ui.widgets import Card, status_tone
from shared.utils.paths import human_duration, storage_root


class HistoryPage(BasePage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "History",
            "Every job submitted to the connected server, plus local experiment A runs stored on this computer.",
        )
        self.jobs: list[dict] = []
        self._worker = None

        refresh = QPushButton("Refresh")
        refresh.setProperty("variant", "chip")
        refresh.clicked.connect(self.refresh)
        self.header.add_action(refresh)
        self.view_button = QPushButton("View results")
        self.view_button.setProperty("variant", "primary")
        self.view_button.setEnabled(False)
        self.view_button.clicked.connect(self.view_results)
        self.header.add_action(self.view_button)

        self._build_server_table()
        self._build_local_table()
        self.body.addStretch(1)

    def _build_server_table(self) -> None:
        card = Card("Server jobs")
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Job", "Status", "Mode", "Device", "Test accuracy", "Created", "ID"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setMinimumHeight(260)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, 7):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.table.itemSelectionChanged.connect(self._on_selection)
        self.table.doubleClicked.connect(lambda _: self.view_results())
        card.body().addWidget(self.table)

        row = QHBoxLayout()
        self.hint = QLabel("Connect to a server to list jobs.")
        self.hint.setProperty("role", "hint")
        self.hint.setWordWrap(True)
        row.addWidget(self.hint, 1)
        self.delete_button = QPushButton("Delete job")
        self.delete_button.setProperty("variant", "danger")
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self.delete_selected)
        row.addWidget(self.delete_button)
        card.body().addLayout(row)
        self.body.addWidget(card)

    def _build_local_table(self) -> None:
        card = Card("Local runs (experiment A)")
        self.local_table = QTableWidget(0, 5)
        self.local_table.setHorizontalHeaderLabels(
            ["Job", "Model", "Test accuracy", "Training time", "Open artifacts"]
        )
        self.local_table.verticalHeader().setVisible(False)
        self.local_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.local_table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.local_table.setMinimumHeight(170)
        self.local_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.local_table.doubleClicked.connect(self._open_local_artifacts)
        card.body().addWidget(self.local_table)
        local_hint = QLabel(
            "Local runs write their model, graphs and reports to the client storage folder. "
            "Double-click a row to open it."
        )
        local_hint.setProperty("role", "hint")
        local_hint.setWordWrap(True)
        card.body().addWidget(local_hint)
        self.body.addWidget(card)

    # ------------------------------------------------------------------- data
    def on_show(self) -> None:
        self.refresh()

    def on_server_connected(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self._populate_local()
        api = self.window.api if self.window.online else None
        if api is None:
            self.jobs = []
            self.table.setRowCount(0)
            self.hint.setText("Connect to a server to list remote jobs.")
            return
        if self._worker is not None and self._worker.isRunning():
            return
        worker = TaskWorker(api.list_jobs)
        worker.done.connect(self._populate)
        worker.failed.connect(lambda message: self.hint.setText(f"Cannot load jobs: {message}"))
        self._worker = worker
        worker.start()

    def _populate(self, jobs: list) -> None:
        self.jobs = jobs
        self.table.setRowCount(0)
        for job in jobs:
            row = self.table.rowCount()
            self.table.insertRow(row)
            metrics = job.get("metrics") or {}
            accuracy = metrics.get("test_accuracy")
            values = [
                job.get("name", "—"),
                job.get("status", "—"),
                job.get("experiment_mode", "—"),
                job.get("device_used", "—"),
                f"{float(accuracy) * 100:.2f}%" if accuracy is not None else "—",
                job.get("created_at", "—"),
                job.get("id", "")[:8],
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 1:
                    tone = status_tone(str(value))
                    item.setForeground(
                        theme.color(
                            {"success": "success", "danger": "danger", "info": "primary", "warning": "warning"}.get(
                                tone, "muted"
                            )
                        )
                    )
                if column == 6:
                    item.setData(0x0100, job.get("id", ""))
                self.table.setItem(row, column, item)
        self.hint.setText(f"{len(jobs)} job(s) on the server. Double-click a row to view results.")

    def _populate_local(self) -> None:
        records = [r for r in self.window.experiments.records() if str(r.get("mode")).upper() == "A"]
        self.local_table.setRowCount(0)
        for record in reversed(records[-30:]):
            row = self.local_table.rowCount()
            self.local_table.insertRow(row)
            accuracy = record.get("test_accuracy")
            values = [
                record.get("job_name", "—"),
                record.get("model", "—"),
                f"{float(accuracy) * 100:.2f}%" if accuracy not in ("", None) else "—",
                human_duration(float(record.get("training_seconds") or 0)),
                "double-click",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(0x0100, record.get("job_id", ""))
                self.local_table.setItem(row, column, item)

    # ----------------------------------------------------------------- actions
    def _on_selection(self) -> None:
        selected = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        has_selection = bool(selected)
        self.view_button.setEnabled(has_selection)
        self.delete_button.setEnabled(has_selection)

    def _selected_job(self) -> dict | None:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        if not rows:
            return None
        job_id = self.table.item(rows[0].row(), 6).data(0x0100)
        for job in self.jobs:
            if job.get("id") == job_id:
                return job
        return None

    def view_results(self) -> None:
        job = self._selected_job()
        if job is None:
            self.window.toast_message("Select a job first.", "warning")
            return
        if job.get("status") != "completed":
            self.window.toast_message(
                f"This job is '{job.get('status')}' — results are only available for completed jobs.",
                "warning",
            )
            return
        self.window.show_page("results")
        self.window.pages["results"].show_job(job.get("id"))

    def delete_selected(self) -> None:
        job = self._selected_job()
        if job is None:
            return
        api = self.window.require_api()
        if api is None:
            return
        answer = QMessageBox.question(
            self,
            "Delete job",
            f"Delete job '{job.get('name')}' and its results from the server?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        worker = TaskWorker(api.delete_job, job.get("id"))
        worker.done.connect(lambda _: self._after_delete())
        worker.failed.connect(lambda message: self.window.toast_message(message, "danger"))
        self._delete_worker = worker
        worker.start()

    def _after_delete(self) -> None:
        self.window.toast_message("Job deleted from the server.", "success")
        self.refresh()

    def _open_local_artifacts(self, index) -> None:
        item = self.local_table.item(index.row(), 0)
        if item is None:
            return
        job_id = item.data(0x0100)
        path = storage_root("client") / "jobs" / str(job_id)
        if path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
        else:
            self.window.toast_message("Artifacts for this run were not found.", "warning")
