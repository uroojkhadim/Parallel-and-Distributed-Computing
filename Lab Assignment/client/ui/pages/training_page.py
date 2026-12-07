"""Training configuration, execution mode selection and job submission."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from client.ui.pages.base import BasePage
from shared.schemas.models import MODEL_LABELS, TrainingConfig
from shared.ui import theme
from shared.ui.widgets import Badge, Card, KeyValueRow, LogView, divider

MODE_DESCRIPTIONS = {
    "A": "Train locally on this computer's CPU. No dataset transfer — useful as the local baseline.",
    "B": "Upload the dataset and train on the server's CPU. Measures remote CPU performance.",
    "C": "Upload the dataset and request the server GPU. If CUDA is unavailable the server reports a CPU fallback.",
    "D": "Full remote pipeline: transfer over the LAN and let the server choose its fastest device automatically.",
}


class TrainingPage(BasePage):
    def __init__(self, window) -> None:
        super().__init__(
            window,
            "Training",
            "Configure the CNN, choose where it runs, then submit. Everything below is used by the real training run.",
        )
        self.mode = "D"
        self._build_config()
        self._build_submission()
        self._select_mode("D")

    def _build_config(self) -> None:
        row = QHBoxLayout()
        row.setSpacing(16)

        card = Card("Model & hyper-parameters")
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        defaults = self.window.settings.default_config or {}
        self.model_combo = QComboBox()
        for key, label in MODEL_LABELS.items():
            self.model_combo.addItem(label, key)
        self.model_combo.setCurrentIndex(max(0, self.model_combo.findData(defaults.get("model_name", "custom_cnn"))))

        self.epochs_spin = QSpinBox()
        self.epochs_spin.setRange(1, 200)
        self.epochs_spin.setValue(int(defaults.get("epochs", 5)))
        self.epochs_spin.setToolTip("Number of full passes over the training split.")

        self.batch_spin = QSpinBox()
        self.batch_spin.setRange(1, 1024)
        self.batch_spin.setValue(int(defaults.get("batch_size", 32)))

        self.lr_spin = QDoubleSpinBox()
        self.lr_spin.setDecimals(6)
        self.lr_spin.setRange(0.000001, 1.0)
        self.lr_spin.setSingleStep(0.0001)
        self.lr_spin.setValue(float(defaults.get("learning_rate", 0.001)))

        self.optimizer_combo = QComboBox()
        for key in ("adam", "adamw", "sgd", "rmsprop"):
            self.optimizer_combo.addItem(key.upper(), key)
        self.optimizer_combo.setCurrentIndex(
            max(0, self.optimizer_combo.findData(defaults.get("optimizer", "adam")))
        )

        self.image_spin = QSpinBox()
        self.image_spin.setRange(32, 512)
        self.image_spin.setSingleStep(32)
        self.image_spin.setValue(int(defaults.get("image_size", 128)))

        self.val_spin = QDoubleSpinBox()
        self.val_spin.setDecimals(2)
        self.val_spin.setRange(0.01, 0.5)
        self.val_spin.setSingleStep(0.05)
        self.val_spin.setValue(float(defaults.get("val_split", 0.15)))

        self.test_spin = QDoubleSpinBox()
        self.test_spin.setDecimals(2)
        self.test_spin.setRange(0.0, 0.3)
        self.test_spin.setSingleStep(0.05)
        self.test_spin.setValue(float(defaults.get("test_split", 0.1)))

        self.seed_spin = QSpinBox()
        self.seed_spin.setRange(0, 999999)
        self.seed_spin.setValue(int(defaults.get("seed", 777)))

        self.workers_spin = QSpinBox()
        self.workers_spin.setRange(0, 16)
        self.workers_spin.setValue(int(defaults.get("num_workers", 2)))
        self.workers_spin.setToolTip("DataLoader worker processes (disables itself in packaged builds).")

        self.device_combo = QComboBox()
        for key, label in (("auto", "Auto (GPU if available)"), ("cpu", "CPU only"), ("cuda", "CUDA GPU")):
            self.device_combo.addItem(label, key)
        self.device_combo.setCurrentIndex(
            max(0, self.device_combo.findData(defaults.get("device", "auto")))
        )

        fields = [
            ("CNN model", self.model_combo, "Optimizer", self.optimizer_combo),
            ("Epochs", self.epochs_spin, "Batch size", self.batch_spin),
            ("Learning rate", self.lr_spin, "Image size", self.image_spin),
            ("Validation split", self.val_spin, "Test split", self.test_spin),
            ("Random seed", self.seed_spin, "DataLoader workers", self.workers_spin),
        ]
        for index, (label_a, widget_a, label_b, widget_b) in enumerate(fields):
            grid.addWidget(QLabel(label_a), index, 0)
            grid.addWidget(widget_a, index, 1)
            grid.addWidget(QLabel(label_b), index, 2)
            grid.addWidget(widget_b, index, 3)
        grid.addWidget(QLabel("Preferred device"), len(fields), 0)
        grid.addWidget(self.device_combo, len(fields), 1)
        card.body().addLayout(grid)

        card.body().addWidget(divider())
        early_row = QHBoxLayout()
        self.early_check = QCheckBox("Enable early stopping")
        self.early_check.setChecked(bool(defaults.get("early_stopping", False)))
        early_row.addWidget(self.early_check)
        early_row.addWidget(QLabel("Patience"))
        self.patience_spin = QSpinBox()
        self.patience_spin.setRange(1, 30)
        self.patience_spin.setValue(int(defaults.get("patience", 3)))
        early_row.addWidget(self.patience_spin)
        early_row.addStretch(1)
        card.body().addLayout(early_row)

        self.config_hint = QLabel(
            "Defaults are beginner-friendly. Larger image sizes and more epochs increase accuracy but take longer."
        )
        self.config_hint.setProperty("role", "hint")
        self.config_hint.setWordWrap(True)
        card.body().addWidget(self.config_hint)
        row.addWidget(card, 3)

        right = QVBoxLayout()
        right.setSpacing(16)
        mode_card = Card("Where should training run?")
        self._mode_group = QButtonGroup(self)
        self._mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        mode_labels = {
            "A": "A · This computer (CPU)",
            "B": "B · Server CPU",
            "C": "C · Server GPU",
            "D": "D · Remote LAN (auto)",
        }
        mode_grid = QGridLayout()
        mode_grid.setSpacing(8)
        for index, (key, label) in enumerate(mode_labels.items()):
            button = QPushButton(label)
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda _=False, m=key: self._select_mode(m))
            self._mode_group.addButton(button)
            self.mode_buttons[key] = button
            mode_grid.addWidget(button, index // 2, index % 2)
        mode_card.body().addLayout(mode_grid)
        self.mode_description = QLabel(MODE_DESCRIPTIONS["D"])
        self.mode_description.setProperty("role", "hint")
        self.mode_description.setWordWrap(True)
        mode_card.body().addWidget(self.mode_description)
        right.addWidget(mode_card)
        row.addLayout(right, 2)
        self.body.addLayout(row)

    def _build_submission(self) -> None:
        card = Card("Submit job")
        top = QHBoxLayout()
        self.dataset_badge = Badge("NO DATASET", "neutral")
        top.addWidget(self.dataset_badge)
        self.dataset_label = QLabel(
            "No dataset selected yet. Open the Dataset page, choose a folder and validate it."
        )
        self.dataset_label.setProperty("role", "hint")
        self.dataset_label.setWordWrap(True)
        top.addWidget(self.dataset_label, 1)
        card.body().addLayout(top)

        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("Job name"))
        self.job_name_edit = QLineEdit("training-run")
        name_row.addWidget(self.job_name_edit, 1)
        card.body().addLayout(name_row)

        phase_row = QHBoxLayout()
        self.phase_badge = Badge("READY", "neutral")
        phase_row.addWidget(self.phase_badge)
        self.phase_label = QLabel("Waiting for a job.")
        self.phase_label.setProperty("role", "hint")
        phase_row.addWidget(self.phase_label, 1)
        card.body().addLayout(phase_row)

        self.transfer_progress = QProgressBar()
        self.transfer_progress.setRange(0, 100)
        self.transfer_progress.setValue(0)
        self.transfer_progress.setFormat("%p%")
        card.body().addWidget(self.transfer_progress)

        buttons = QHBoxLayout()
        self.submit_button = QPushButton("Start training")
        self.submit_button.setProperty("variant", "primary")
        self.submit_button.clicked.connect(self.submit)
        buttons.addWidget(self.submit_button)
        self.cancel_button = QPushButton("Cancel upload")
        self.cancel_button.setProperty("variant", "danger")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.window.cancel_transfer)
        buttons.addWidget(self.cancel_button)
        buttons.addStretch(1)
        card.body().addLayout(buttons)

        self.summary_rows = {
            "images": KeyValueRow("Training images", "—"),
            "classes": KeyValueRow("Classes", "—"),
            "split": KeyValueRow("Train / val / test", "—"),
            "device": KeyValueRow("Destination", "—"),
        }
        for row_widget in self.summary_rows.values():
            card.body().addWidget(row_widget)

        card.body().addWidget(QLabel("ACTIVITY LOG"))
        card.body().itemAt(card.body().count() - 1).widget().setProperty("role", "cardTitle")
        self.log_view = LogView()
        self.log_view.setMinimumHeight(140)
        self.log_view.setMaximumHeight(200)
        card.body().addWidget(self.log_view)
        self.body.addWidget(card)

    # ------------------------------------------------------------------ helpers
    def current_config(self) -> dict:
        config = TrainingConfig(
            model_name=self.model_combo.currentData(),
            epochs=self.epochs_spin.value(),
            batch_size=self.batch_spin.value(),
            learning_rate=self.lr_spin.value(),
            optimizer=self.optimizer_combo.currentData(),
            image_size=self.image_spin.value(),
            val_split=self.val_spin.value(),
            test_split=self.test_spin.value(),
            seed=self.seed_spin.value(),
            num_workers=self.workers_spin.value(),
            early_stopping=self.early_check.isChecked(),
            patience=self.patience_spin.value(),
            device=self.device_combo.currentData(),
            pretrained=False,
        )
        config.validate_choices()
        return config.model_dump()

    def _select_mode(self, mode: str) -> None:
        self.mode = mode
        self.mode_buttons[mode].setChecked(True)
        self.mode_description.setText(MODE_DESCRIPTIONS[mode])
        device_key = {"B": "cpu", "C": "cuda"}.get(mode)
        if device_key:
            self.device_combo.setCurrentIndex(max(0, self.device_combo.findData(device_key)))
            self.device_combo.setEnabled(False)
        else:
            self.device_combo.setEnabled(True)
        self._update_summary()

    def on_dataset_changed(self) -> None:
        analysis = self.window.analysis
        if not analysis:
            self.dataset_badge.set_status("NO DATASET", "neutral")
            self.dataset_label.setText(
                "No dataset selected yet. Open the Dataset page, choose a folder and validate it."
            )
            self.submit_button.setEnabled(False)
            return
        self.dataset_badge.set_status("DATASET READY", "success")
        self.dataset_label.setText(
            f"{analysis['name']} · {analysis['total_images']:,} images · "
            f"{len(analysis['classes'])} classes · {analysis['root']}"
        )
        self.submit_button.setEnabled(True)
        self._update_summary()

    def _update_summary(self) -> None:
        analysis = self.window.analysis
        if not analysis:
            return
        self.summary_rows["images"].set_value(f"{analysis['total_images']:,}")
        self.summary_rows["classes"].set_value(str(len(analysis["classes"])))
        self.summary_rows["split"].set_value(
            f"{analysis['train_count']} / {analysis['val_count']} / {analysis['test_count']}"
        )
        destination = "This computer (CPU)" if self.mode == "A" else (
            f"Server · device {self.device_combo.currentData()}"
        )
        self.summary_rows["device"].set_value(destination)

    # ------------------------------------------------------------------- submit
    def submit(self) -> None:
        analysis = self.window.analysis
        if not analysis:
            self.window.toast_message("Validate a dataset first (Dataset page).", "warning")
            self.window.show_page("dataset")
            return
        try:
            config = self.current_config()
        except ValueError as exc:
            self.window.toast_message(str(exc), "danger")
            return
        name = self.job_name_edit.text().strip() or "training-run"
        self.window.settings.default_config = config
        self.window.settings.save()
        self.log_view.setPlainText("")
        self.transfer_progress.setValue(0)
        self.append_log(f"Preparing job '{name}' in mode {self.mode}")
        if self.mode == "A":
            self.set_busy(True, "Training locally…")
            self.window.start_local_training(config, name)
        else:
            self.window.start_remote_training(self.mode, config, name)

    def set_busy(self, busy: bool, message: str = "") -> None:
        self.submit_button.setEnabled(not busy and bool(self.window.analysis))
        self.submit_button.setText("Working…" if busy else "Start training")
        self.cancel_button.setEnabled(busy and self.mode != "A")
        for button in self.mode_buttons.values():
            button.setEnabled(not busy)
        if busy:
            self.phase_badge.set_status("WORKING", "info")
            self.phase_label.setText(message)
        else:
            self.phase_badge.set_status("READY", "neutral")

    def on_transfer_phase(self, phase: str, percent: float, detail: str, speed: float) -> None:
        labels = {
            "archiving": ("ARCHIVING", "info"),
            "connecting": ("CONNECTING", "info"),
            "uploading": ("UPLOADING", "info"),
            "validating": ("VALIDATING", "warning"),
            "submitting": ("SUBMITTING", "warning"),
            "done": ("DONE", "success"),
        }
        label, tone = labels.get(phase, (phase.upper(), "info"))
        self.phase_badge.set_status(label, tone)
        self.phase_label.setText(detail or label.title())
        self.transfer_progress.setValue(int(percent))
        if speed > 0:
            self.append_log(f"{label}: {detail}")

    def append_log(self, line: str) -> None:
        self.log_view.append_line(line)

    def on_server_connected(self) -> None:
        self._update_summary()

    def rebuild_theme(self) -> None:
        self.dataset_badge.set_tone(status_tone_badge(self.dataset_badge.text()))


def status_tone_badge(text: str) -> str:
    return "success" if "READY" in (text or "").upper() else "neutral"
