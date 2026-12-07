"""Datasets received from clients."""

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

from server.ui.pages.base import ServerPage
from shared.ui import theme
from shared.ui.widgets import Card
from shared.utils.paths import human_size


class ServerDatasetsPage(ServerPage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Datasets",
            "Image datasets uploaded by clients, validated on arrival and stored inside the server storage folder.",
        )
        refresh = QPushButton("Refresh")
        refresh.setProperty("variant", "chip")
        refresh.clicked.connect(self.refresh)
        self.header.add_action(refresh)

        card = Card("Received datasets")
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(
            ["Name", "Classes", "Images", "Size", "Invalid", "Received", "Dataset ID"]
        )
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setMinimumHeight(300)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for column in range(1, 7):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        card.body().addWidget(self.table)

        buttons = QHBoxLayout()
        self.hint = QLabel("Datasets are stored under the server storage folder and are never modified by jobs.")
        self.hint.setProperty("role", "hint")
        self.hint.setWordWrap(True)
        buttons.addWidget(self.hint, 1)
        open_folder = QPushButton("Open folder")
        open_folder.setProperty("variant", "chip")
        open_folder.clicked.connect(self._open_folder)
        buttons.addWidget(open_folder)
        delete = QPushButton("Delete dataset")
        delete.setProperty("variant", "danger")
        delete.clicked.connect(self._delete)
        buttons.addWidget(delete)
        card.body().addLayout(buttons)
        self.body.addWidget(card)
        self.body.addStretch(1)

        self.datasets: list[dict] = []

    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        self.datasets = self.window.manager.list_datasets()
        self.table.setRowCount(0)
        total = 0
        for dataset in self.datasets:
            row = self.table.rowCount()
            self.table.insertRow(row)
            total += int(dataset.get("size_bytes", 0) or 0)
            values = [
                dataset.get("name", "—"),
                len(dataset.get("classes", [])),
                dataset.get("total_images", 0),
                human_size(dataset.get("size_bytes", 0)),
                dataset.get("invalid_images", 0),
                dataset.get("original_filename", "—"),
                dataset.get("dataset_id", "")[:8],
            ]
            for column, value in enumerate(values):
                item = QTableWidgetItem(str(value))
                if column == 6:
                    item.setData(0x0100, dataset.get("dataset_id", ""))
                if column == 4 and int(dataset.get("invalid_images", 0) or 0):
                    item.setForeground(theme.color("warning"))
                self.table.setItem(row, column, item)
        self.hint.setText(
            f"{len(self.datasets)} dataset(s) · {human_size(total)} stored"
            if self.datasets
            else "No datasets received yet. Clients upload a compressed archive when submitting a job."
        )

    def _selected_id(self) -> str | None:
        model = self.table.selectionModel()
        rows = model.selectedRows() if model else []
        if not rows:
            return None
        item = self.table.item(rows[0].row(), 6)
        return item.data(0x0100) if item else None

    def _delete(self) -> None:
        dataset_id = self._selected_id()
        if not dataset_id:
            self.window.toast_message("Select a dataset first.", "warning")
            return
        answer = QMessageBox.question(
            self,
            "Delete dataset",
            "Delete this dataset from the server storage? Jobs that already used it keep their results.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        if self.window.manager.delete_dataset(dataset_id):
            self.window.toast_message("Dataset deleted.", "success")
        else:
            self.window.toast_message("Dataset is in use by a running job.", "warning")
        self.refresh()

    def _open_folder(self) -> None:
        dataset_id = self._selected_id()
        base = self.window.manager.datasets_dir
        path = base / dataset_id if dataset_id else base
        if Path(path).exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
