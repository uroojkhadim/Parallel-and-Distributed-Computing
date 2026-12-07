"""Dataset selection, validation, statistics and preview."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from client.services.preview import load_thumbnail
from client.ui.pages.base import BasePage
from client.workers.workers import AnalyzeWorker
from shared.ui import theme
from shared.ui.widgets import Badge, Card, StatCard
from shared.utils.paths import human_size


class ClassBar(QWidget):
    """One row of the class distribution chart."""

    def __init__(self, name: str, count: int, maximum: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(10)
        label = QLabel(name)
        label.setMinimumWidth(120)
        label.setMaximumWidth(220)
        label.setToolTip(name)
        layout.addWidget(label)
        bar = QProgressBar()
        bar.setRange(0, max(maximum, 1))
        bar.setValue(count)
        bar.setTextVisible(False)
        bar.setFixedHeight(9)
        layout.addWidget(bar, 1)
        count_label = QLabel(f"{count}")
        count_label.setProperty("role", "muted")
        count_label.setMinimumWidth(60)
        count_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(count_label)


class DatasetPage(BasePage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Dataset",
            "Pick an ImageFolder-style dataset (dataset/class/image.jpg). Files are validated but never loaded into RAM.",
        )
        self.analyzer = None
        self.thumbnails: list[QLabel] = []

        pick = QPushButton("Choose folder…")
        pick.setProperty("variant", "primary")
        pick.clicked.connect(self.browse)
        self.header.add_action(pick)

        self._build_selection()
        self._build_stats()
        self._build_details()
        self.body.addStretch(1)

    # ------------------------------------------------------------------- build
    def _build_selection(self) -> None:
        card = Card("Dataset location")
        row = QHBoxLayout()
        row.setSpacing(10)
        self.path_edit = QLineEdit(self.window.settings.last_dataset_dir or "")
        self.path_edit.setPlaceholderText(r"e.g. D:\datasets\flowers")
        row.addWidget(self.path_edit, 1)
        browse = QPushButton("Browse")
        browse.clicked.connect(self.browse)
        row.addWidget(browse)
        self.analyze_button = QPushButton("Validate dataset")
        self.analyze_button.setProperty("variant", "primary")
        self.analyze_button.clicked.connect(self.analyze)
        row.addWidget(self.analyze_button)
        card.body().addLayout(row)

        self.status_row = QHBoxLayout()
        self.status_badge = Badge("NO DATASET", "neutral")
        self.status_row.addWidget(self.status_badge)
        self.status_label = QLabel("Choose a folder to validate its structure, images and class balance.")
        self.status_label.setProperty("role", "hint")
        self.status_label.setWordWrap(True)
        self.status_row.addWidget(self.status_label, 1)
        card.body().addLayout(self.status_row)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.progress.setProperty("thin", "true")
        card.body().addWidget(self.progress)
        self.body.addWidget(card)

    def _build_stats(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(14)
        self.images_stat = StatCard("Images", "0", "No dataset loaded", "primary", "dataset")
        self.classes_stat = StatCard("Classes", "0", "—", "accent", "chip")
        self.size_stat = StatCard("Size on disk", "0 B", "—", "success", "results")
        self.invalid_stat = StatCard("Invalid images", "0", "—", "danger", "alert")
        for card in (self.images_stat, self.classes_stat, self.size_stat, self.invalid_stat):
            row.addWidget(card, 1)
        self.body.addLayout(row)

    def _build_details(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        distribution = Card("Class distribution")
        self.distribution_container = QWidget()
        self.distribution_layout = QVBoxLayout(self.distribution_container)
        self.distribution_layout.setContentsMargins(0, 0, 0, 0)
        self.distribution_layout.setSpacing(2)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(self.distribution_container)
        scroll.setMinimumHeight(150)
        scroll.setMaximumHeight(240)
        distribution.body().addWidget(scroll)
        self.split_label = QLabel("")
        self.split_label.setProperty("role", "hint")
        self.split_label.setWordWrap(True)
        distribution.body().addWidget(self.split_label)
        row.addWidget(distribution, 1)

        preview_card = Card("Preview")
        self.preview_grid = QGridLayout()
        self.preview_grid.setSpacing(8)
        self.preview_placeholder = QLabel("Select a dataset to see sample images from each class.")
        self.preview_placeholder.setProperty("role", "hint")
        self.preview_placeholder.setWordWrap(True)
        self.preview_grid.addWidget(self.preview_placeholder, 0, 0)
        preview_card.body().addLayout(self.preview_grid)
        row.addWidget(preview_card, 1)
        self.body.addLayout(row)

        issues = Card("Validation")
        self.warnings_label = QLabel("No validation results yet.")
        self.warnings_label.setProperty("role", "hint")
        self.warnings_label.setWordWrap(True)
        issues.body().addWidget(self.warnings_label)
        self.invalid_label = QLabel("")
        self.invalid_label.setProperty("role", "hint")
        self.invalid_label.setWordWrap(True)
        issues.body().addWidget(self.invalid_label)
        continue_row = QHBoxLayout()
        continue_row.addStretch(1)
        self.continue_button = QPushButton("Continue to training")
        self.continue_button.setProperty("variant", "primary")
        self.continue_button.setEnabled(False)
        self.continue_button.clicked.connect(self._continue)
        continue_row.addWidget(self.continue_button)
        issues.body().addLayout(continue_row)
        self.body.addWidget(issues)

    # ------------------------------------------------------------------ actions
    def browse(self) -> None:
        start = self.path_edit.text() or str(Path.home())
        folder = QFileDialog.getExistingDirectory(self, "Select dataset folder", start)
        if folder:
            self.path_edit.setText(folder)
            self.analyze()

    def _splits(self) -> tuple[float, float, int]:
        training = self.window.pages.get("training") if getattr(self.window, "pages", None) else None
        if training is not None:
            config = training.current_config()
            return float(config["val_split"]), float(config["test_split"]), int(config["seed"])
        defaults = self.window.settings.default_config or {}
        return float(defaults.get("val_split", 0.15)), float(defaults.get("test_split", 0.1)), int(
            defaults.get("seed", 777)
        )

    def analyze(self) -> None:
        root = self.path_edit.text().strip()
        if not root:
            self.window.toast_message("Choose a dataset folder first.", "warning")
            return
        if not Path(root).is_dir():
            self.window.toast_message("That folder does not exist.", "danger")
            return
        val_split, test_split, seed = self._splits()
        self.progress.setVisible(True)
        self.analyze_button.setEnabled(False)
        self.status_badge.set_status("ANALYSING", "info")
        self.status_label.setText("Scanning folder structure and validating images…")
        worker = AnalyzeWorker(root, val_split, test_split, seed)
        worker.analyzed.connect(self._on_analyzed)
        worker.failed.connect(self._on_failed)
        self.analyzer = worker
        worker.start()

    def _on_failed(self, message: str) -> None:
        self.progress.setVisible(False)
        self.analyze_button.setEnabled(True)
        self.status_badge.set_status("INVALID", "danger")
        self.status_label.setText(message)
        self.window.toast_message(message, "danger", 8000)

    def _on_analyzed(self, analysis: dict) -> None:
        self.progress.setVisible(False)
        self.analyze_button.setEnabled(True)
        self.window.settings.last_dataset_dir = analysis["root"]
        self.window.settings.save()

        classes = analysis["classes"]
        self.status_badge.set_status("VALID", "success") if classes else self.status_badge.set_status(
            "INVALID", "danger"
        )
        self.status_label.setText(
            f"{analysis['total_images']} images across {len(classes)} classes · "
            f"{human_size(analysis['size_bytes'])} · "
            + (
                f"dimensions {analysis.get('min_width', 0)}×{analysis.get('min_height', 0)} to "
                f"{analysis.get('max_width', 0)}×{analysis.get('max_height', 0)}"
                if analysis.get("avg_width")
                else "dimensions unavailable"
            )
        )
        self.images_stat.set_value(f"{analysis['total_images']:,}", f"{analysis['valid_images']:,} validated")
        self.classes_stat.set_value(str(len(classes)), ", ".join(classes[:3]) + ("…" if len(classes) > 3 else ""))
        self.size_stat.set_value(human_size(analysis["size_bytes"]), f"{analysis['root']}")
        self.invalid_stat.set_value(
            str(analysis["invalid_images"]),
            "All images readable" if analysis["invalid_images"] == 0 else "Excluded from training",
        )
        self.split_label.setText(
            f"Train / validation / test with current settings: "
            f"{analysis['train_count']} / {analysis['val_count']} / {analysis['test_count']} images"
        )
        self._populate_distribution(analysis)
        self._populate_previews(analysis)
        warnings = analysis.get("warnings") or []
        self.warnings_label.setText(
            "\n".join(f"• {w}" for w in warnings) if warnings else
            "Dataset structure is valid. Each class folder contains readable images."
        )
        if analysis.get("invalid_files"):
            preview = "\n".join(analysis["invalid_files"][:5])
            more = len(analysis["invalid_files"]) - 5
            self.invalid_label.setText(
                "Unreadable files (first 5):\n" + preview + (f"\n… and {more} more" if more > 0 else "")
            )
        else:
            self.invalid_label.setText("")
        self.continue_button.setEnabled(bool(classes))
        self.window.set_analysis(analysis if classes else None)
        self.window.toast_message(
            f"Dataset validated: {analysis['total_images']} images, {len(classes)} classes", "success"
        )

    def _populate_distribution(self, analysis: dict) -> None:
        while self.distribution_layout.count():
            item = self.distribution_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        counts = analysis.get("class_counts", {})
        if not counts:
            self.distribution_layout.addWidget(QLabel("No classes detected."))
            return
        maximum = max(counts.values())
        for name, count in sorted(counts.items(), key=lambda kv: -kv[1])[:14]:
            self.distribution_layout.addWidget(ClassBar(name, count, maximum))
        if len(counts) > 14:
            more = QLabel(f"+ {len(counts) - 14} more classes")
            more.setProperty("role", "hint")
            self.distribution_layout.addWidget(more)
        self.distribution_layout.addStretch(1)

    def _populate_previews(self, analysis: dict) -> None:
        for label in self.thumbnails:
            label.deleteLater()
        self.thumbnails.clear()
        while self.preview_grid.count():
            item = self.preview_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        previews = analysis.get("previews", [])
        if not previews:
            label = QLabel("No preview images available.")
            label.setProperty("role", "hint")
            self.preview_grid.addWidget(label, 0, 0)
            return
        for index, item in enumerate(previews[:8]):
            cell = QWidget()
            cell_layout = QVBoxLayout(cell)
            cell_layout.setContentsMargins(0, 0, 0, 0)
            cell_layout.setSpacing(4)
            image_label = QLabel()
            image_label.setFixedSize(112, 96)
            image_label.setAlignment(Qt.AlignCenter)
            image_label.setStyleSheet(
                f"background: {theme.palette()['surface_alt']}; border-radius: 8px;"
            )
            qimage = load_thumbnail(item["path"], 112)
            if qimage is not None:
                image_label.setPixmap(
                    QPixmap.fromImage(qimage).scaled(
                        112, 96, Qt.KeepAspectRatio, Qt.SmoothTransformation
                    )
                )
            else:
                image_label.setText("unreadable")
            caption = QLabel(item["label"])
            caption.setProperty("role", "hint")
            caption.setAlignment(Qt.AlignCenter)
            cell_layout.addWidget(image_label)
            cell_layout.addWidget(caption)
            self.preview_grid.addWidget(cell, index // 4, index % 4)
            self.thumbnails.append(image_label)

    def _continue(self) -> None:
        if self.window.analysis:
            self.window.show_page("training")

    def on_show(self) -> None:
        if self.window.analysis and not self.continue_button.isEnabled():
            self.continue_button.setEnabled(True)
