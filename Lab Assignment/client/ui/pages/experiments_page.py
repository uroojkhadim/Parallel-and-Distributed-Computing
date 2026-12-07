"""CPU vs GPU experiment comparison dashboard (PDP assignment experiments A–D)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from client.services.experiments import MODE_LABELS
from client.ui.pages.base import BasePage
from shared.ui import theme
from shared.ui.widgets import BarChartWidget, Card, StatCard
from shared.utils.paths import human_duration


class ExperimentsPage(BasePage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Experiments",
            "Recorded runs for experiments A–D. Only measured values are shown — nothing is estimated or simulated.",
        )

        export_csv = QPushButton("Export CSV")
        export_csv.setProperty("variant", "chip")
        export_csv.clicked.connect(self.export_csv)
        self.header.add_action(export_csv)
        export_html = QPushButton("Export HTML report")
        export_html.setProperty("variant", "primary")
        export_html.clicked.connect(self.export_html)
        self.header.add_action(export_html)

        self._build_stats()
        self._build_chart()
        self._build_table()
        self.body.addStretch(1)

    def _build_stats(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(14)
        self.runs_stat = StatCard("Recorded runs", "0", "Across all modes", "primary", "experiments")
        self.best_stat = StatCard("Best test accuracy", "—", "Across recorded runs", "success", "check")
        self.speed_stat = StatCard("Fastest training", "—", "Wall clock", "accent", "training")
        self.gpu_stat = StatCard("GPU runs", "0", "Runs that really used CUDA", "primary", "chip")
        for card in (self.runs_stat, self.best_stat, self.speed_stat, self.gpu_stat):
            row.addWidget(card, 1)
        self.body.addLayout(row)

    def _build_chart(self) -> None:
        card = Card("Mode comparison")
        self.chart = BarChartWidget("Training vs transfer time per mode (seconds)")
        card.body().addWidget(self.chart)
        legend = QLabel(
            "A = client CPU · B = server CPU · C = server GPU · D = remote GPU via LAN. "
            "Bars show the mean of recorded runs per mode."
        )
        legend.setProperty("role", "hint")
        legend.setWordWrap(True)
        card.body().addWidget(legend)
        self.body.addWidget(card)

    def _build_table(self) -> None:
        card = Card("Recorded measurements")
        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels(
            [
                "Time", "Mode", "Job", "Device", "Train (s)", "Transfer (s)",
                "Test acc", "Test loss", "CPU %", "GPU %",
            ]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setMinimumHeight(280)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        card.body().addWidget(self.table)

        row = QHBoxLayout()
        self.empty_hint = QLabel(
            "No runs recorded yet. Complete a training job (mode A–D) and it appears here automatically."
        )
        self.empty_hint.setProperty("role", "hint")
        self.empty_hint.setWordWrap(True)
        row.addWidget(self.empty_hint, 1)
        delete = QPushButton("Delete selected")
        delete.setProperty("variant", "chip")
        delete.clicked.connect(self.delete_selected)
        row.addWidget(delete)
        clear = QPushButton("Clear all")
        clear.setProperty("variant", "danger")
        clear.clicked.connect(self.clear_all)
        row.addWidget(clear)
        card.body().addLayout(row)
        self.body.addWidget(card)

    # -------------------------------------------------------------------- data
    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        records = self.window.experiments.records()
        self._update_stats(records)
        self._update_chart(records)
        self.table.setRowCount(0)
        for record in reversed(records):
            row = self.table.rowCount()
            self.table.insertRow(row)
            accuracy = record.get("test_accuracy")
            values = [
                record.get("timestamp", ""),
                record.get("mode", ""),
                record.get("job_name", ""),
                record.get("device", ""),
                f"{float(record.get('training_seconds') or 0):.1f}",
                f"{float(record.get('transfer_seconds') or 0):.1f}",
                f"{float(accuracy) * 100:.2f}%" if accuracy not in ("", None) else "—",
                f"{float(record.get('test_loss') or 0):.4f}",
                f"{float(record.get('peak_cpu_percent') or 0):.0f}",
                f"{float(record.get('peak_gpu_percent') or 0):.0f}",
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 0:
                    item.setData(0x0100, record.get("id", ""))
                if column == 1:
                    item.setToolTip(MODE_LABELS.get(str(value).upper(), ""))
                    item.setForeground(theme.color("primary"))
                self.table.setItem(row, column, item)
        self.empty_hint.setText(
            f"{len(records)} run(s) recorded."
            if records
            else "No runs recorded yet. Complete a training job (mode A–D) and it appears here automatically."
        )

    def _update_stats(self, records: list) -> None:
        self.runs_stat.set_value(str(len(records)), "Across modes A–D")
        accuracies = [
            float(r.get("test_accuracy"))
            for r in records
            if r.get("test_accuracy") not in ("", None)
        ]
        self.best_stat.set_value(f"{max(accuracies) * 100:.2f}%" if accuracies else "—", "best measured")
        times = [
            float(r.get("training_seconds"))
            for r in records
            if float(r.get("training_seconds") or 0) > 0
        ]
        self.speed_stat.set_value(human_duration(min(times)) if times else "—", "fastest run")
        gpu_runs = sum(1 for r in records if str(r.get("device", "")).lower() == "cuda")
        self.gpu_stat.set_value(str(gpu_runs), f"of {len(records)} runs")

    def _update_chart(self, records: list) -> None:
        groups = ["A", "B", "C", "D"]
        totals: dict[str, list[float]] = {mode: [] for mode in groups}
        transfers: dict[str, list[float]] = {mode: [] for mode in groups}
        for record in records:
            mode = str(record.get("mode", "")).upper()
            if mode not in totals:
                continue
            totals[mode].append(float(record.get("training_seconds") or 0))
            transfers[mode].append(float(record.get("transfer_seconds") or 0))

        def mean(values: list[float]) -> float:
            return sum(values) / len(values) if values else 0.0

        palette = theme.palette()
        self.chart.set_data(
            [f"{mode} ({len(totals[mode])})" if totals[mode] else mode for mode in groups],
            [
                {
                    "label": "Training (s)",
                    "color": palette["primary"],
                    "values": [mean(totals[m]) for m in groups],
                },
                {
                    "label": "Transfer (s)",
                    "color": palette["accent"],
                    "values": [mean(transfers[m]) for m in groups],
                },
            ],
        )

    # ----------------------------------------------------------------- actions
    def _selected_ids(self) -> list[str]:
        rows = self.table.selectionModel().selectedRows() if self.table.selectionModel() else []
        return [self.table.item(index.row(), 0).data(0x0100) for index in rows]

    def delete_selected(self) -> None:
        selected = self._selected_ids()
        if not selected:
            self.window.toast_message("Select one or more recorded runs first.", "warning")
            return
        for record_id in selected:
            self.window.experiments.remove(record_id)
        self.refresh()
        self.window.toast_message(f"Removed {len(selected)} record(s).", "success")

    def clear_all(self) -> None:
        if not self.window.experiments.records():
            return
        answer = QMessageBox.question(
            self,
            "Clear experiments",
            "Delete all recorded experiment measurements? This cannot be undone.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.window.experiments.clear()
        self.refresh()

    def export_csv(self) -> None:
        default = self.window.settings.downloads_dir / "gpushare_experiments.csv"
        target, _ = QFileDialog.getSaveFileName(self, "Export experiments (CSV)", str(default), "CSV (*.csv)")
        if not target:
            return
        try:
            self.window.experiments.export_csv(Path(target))
            self.window.toast_message(f"CSV exported to {target}", "success")
        except Exception as exc:
            self.window.toast_message(f"Export failed: {exc}", "danger")

    def export_html(self) -> None:
        default = self.window.settings.downloads_dir / "gpushare_experiment_report.html"
        target, _ = QFileDialog.getSaveFileName(self, "Export report (HTML)", str(default), "HTML (*.html)")
        if not target:
            return
        try:
            self.window.experiments.export_html(Path(target))
            self.window.toast_message(f"Report exported to {target}", "success")
        except Exception as exc:
            self.window.toast_message(f"Export failed: {exc}", "danger")
