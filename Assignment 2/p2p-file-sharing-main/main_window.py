import json
import logging
import os
import platform
import shutil
import sys
import tempfile
import threading
import time
from ctypes import byref, c_int, windll

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStyle,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from core import (
    P2PApp,
    compute_md5,
    get_active_ipv4_interfaces,
    get_local_ip,
    get_resource_path,
    sanitize_filename,
)
from history_manager import HistoryManager
from localization import LanguageManager
from recipient_dialog import RecipientSelectionDialog
from settings_manager import SettingsManager
from web_server import MAX_CONNECTIONS, WebServerThread

DARK_THEME = """
    QMainWindow, QWidget { background-color: #181a1f; color: #f0f2f5; font-family: 'Segoe UI', Arial, sans-serif; }
    QLabel, QLineEdit, QCheckBox, QPushButton, QTableWidget, QListWidget, QTextEdit {
        color: #f0f2f5; font-size: 13px;
    }
    QFrame#headerBanner {
        background-color: #1f2430;
        border-bottom: 1px solid #2f3747;
    }
    QLineEdit, QTableWidget, QListWidget, QTextEdit {
        background-color: #232730; border: 1px solid #3a4150; border-radius: 4px; padding: 5px;
    }
    QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #6b7280; background-color: #2b303b; border-radius: 3px; }
    QCheckBox::indicator:checked { background-color: #0078d7; border: 1px solid #0078d7; }
    QPushButton { background-color: #2b313d; border: 1px solid #444c5c; border-radius: 5px; padding: 6px 12px; }
    QPushButton:hover { background-color: #363d4c; }
    QPushButton:disabled { background-color: #20232b; color: #6c7380; border-color: #2e333e; }
    QPushButton#primaryBtn { background-color: #0078d7; border-color: #0066b8; color: #ffffff; font-weight: bold; }
    QPushButton#primaryBtn:hover { background-color: #1084e0; }
    QPushButton#primaryBtn:disabled { background-color: #24384c; color: #7f97ad; border-color: #2c4359; }
    QProgressBar { border: 1px solid #3a4150; background: #232730; color: white; text-align: center; border-radius: 4px; min-height: 20px; }
    QProgressBar::chunk { background-color: #00b894; border-radius: 3px; }
    QHeaderView::section { background-color: #272c36; color: #e5e7eb; border: 1px solid #3a4150; padding: 4px; }
    QTableWidget { gridline-color: #323846; }
    QTabWidget::pane { border: 1px solid #323846; }
    QTabBar::tab { background: #232730; color: #cbd5e1; padding: 7px 14px; border: 1px solid #323846; border-bottom-color: #323846; border-top-left-radius: 5px; border-top-right-radius: 5px; }
    QTabBar::tab:selected { background: #2f3542; color: #ffffff; font-weight: bold; border-bottom-color: #2f3542; }
"""

LIGHT_THEME = """
    QMainWindow, QWidget { background-color: #f3f5f8; color: #1a1d24; font-family: 'Segoe UI', Arial, sans-serif; }
    QLabel, QLineEdit, QCheckBox, QPushButton, QTableWidget, QListWidget, QTextEdit {
        color: #1a1d24; font-size: 13px;
    }
    QFrame#headerBanner {
        background-color: #e4ebf5;
        border-bottom: 1px solid #c6d1e0;
    }
    QLineEdit, QTableWidget, QListWidget, QTextEdit {
        background-color: #ffffff; border: 1px solid #c5cbd6; border-radius: 4px; padding: 5px; color: #1a1d24;
    }
    QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #8c96a6; background-color: #ffffff; border-radius: 3px; }
    QCheckBox::indicator:checked { background-color: #0078d7; border: 1px solid #0078d7; }
    QPushButton { background-color: #e6e9ef; border: 1px solid #bfc6d1; border-radius: 5px; padding: 6px 12px; color: #1a1d24; }
    QPushButton:hover { background-color: #d9dfe8; }
    QPushButton:disabled { background-color: #eceff4; color: #9aa2b0; border-color: #d6dbe3; }
    QPushButton#primaryBtn { background-color: #0078d7; border-color: #0066b8; color: #ffffff; font-weight: bold; }
    QPushButton#primaryBtn:hover { background-color: #1084e0; }
    QPushButton#primaryBtn:disabled { background-color: #9ec5e6; color: #eef5fb; border-color: #8bb8de; }
    QProgressBar { border: 1px solid #bfc6d1; background: #e9edf3; color: #1a1d24; text-align: center; border-radius: 4px; min-height: 20px; }
    QProgressBar::chunk { background-color: #00a884; border-radius: 3px; }
    QHeaderView::section { background-color: #dde3ec; color: #1a1d24; border: 1px solid #c5cbd6; padding: 4px; }
    QTableWidget { gridline-color: #d5dce6; }
    QTabWidget::pane { border: 1px solid #c5cbd6; }
    QTabBar::tab { background: #e2e7ef; color: #333a47; padding: 7px 14px; border: 1px solid #c5cbd6; border-bottom-color: #c5cbd6; border-top-left-radius: 5px; border-top-right-radius: 5px; }
    QTabBar::tab:selected { background: #f3f5f8; color: #111827; font-weight: bold; border-bottom-color: #f3f5f8; }
"""

log_path = os.path.join(tempfile.gettempdir(), "lanshare_app.log")
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", filename=log_path)


class TimedMessageBox(QMessageBox):
    """QMessageBox with automatic timeout."""

    def __init__(self, timeout_ms=10000, parent=None):
        super().__init__(parent)
        self.timeout_ms = timeout_ms
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.reject)

    def exec(self):
        self.timer.start(self.timeout_ms)
        return super().exec()


class MD5Worker(QThread):
    """Background worker to compute MD5 previews without freezing the UI."""

    md5_calculated = pyqtSignal(str, str)

    def __init__(self, filepaths):
        super().__init__()
        self.filepaths = list(filepaths)
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        for fp in self.filepaths:
            if self._cancelled:
                break
            if os.path.isdir(fp):
                self.md5_calculated.emit(fp, "Folder")
                continue
            try:
                md5 = compute_md5(fp)
                self.md5_calculated.emit(fp, md5)
            except Exception as e:
                logging.error(f"MD5 Error for {fp}: {e}")
                self.md5_calculated.emit(fp, "Error")


class DiscoveryWorker(QThread):
    """Asynchronous LAN peer discovery worker (keeps UI responsive)."""

    peers_found = pyqtSignal(list, bool)  # list of peer dicts, is_manual

    def __init__(self, timeout=2.0, is_manual=False):
        super().__init__()
        self.timeout = timeout
        self.is_manual = is_manual

    def run(self):
        try:
            discover_app = P2PApp("send", compress=False)
            peers = discover_app.discover_peers_detailed(timeout=self.timeout)
            self.peers_found.emit(peers, self.is_manual)
        except Exception as e:
            logging.error(f"Discovery worker error: {e}")
            self.peers_found.emit([], self.is_manual)


class SendDataDialog(QDialog):
    """Dialog to compose text/raw data for direct LAN transfer."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Send Text / Data over LAN")
        self.setMinimumSize(440, 300)
        layout = QVBoxLayout(self)

        layout.addWidget(QLabel("Label / Title:"))
        self.title_input = QLineEdit("LAN Data Snippet")
        layout.addWidget(self.title_input)

        layout.addWidget(QLabel("Text or Data Payload:"))
        self.text_input = QTextEdit()
        self.text_input.setPlaceholderText("Paste text, notes, links, or structured data to send directly over LAN...")
        layout.addWidget(self.text_input)

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        send_btn = QPushButton("Send Data")
        send_btn.setObjectName("primaryBtn")
        send_btn.clicked.connect(self.accept)
        btns.addWidget(cancel_btn)
        btns.addWidget(send_btn)
        layout.addLayout(btns)

    def get_data(self):
        return self.title_input.text().strip() or "Text Data", self.text_input.toPlainText()


class ReceivedDataDialog(QDialog):
    """Display incoming text/data transferred over LAN with copy and save actions."""

    def __init__(self, sender, title, content, save_dir, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Received Data: {title}")
        self.setMinimumSize(460, 320)
        self.content = content
        self.title = title
        self.save_dir = save_dir

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f"From: {sender}  |  Title: {title}"))

        self.viewer = QTextEdit()
        self.viewer.setReadOnly(True)
        self.viewer.setPlainText(content)
        layout.addWidget(self.viewer)

        btns = QHBoxLayout()
        copy_btn = QPushButton("Copy to Clipboard")
        copy_btn.clicked.connect(self._copy)
        save_btn = QPushButton("Save as .txt")
        save_btn.clicked.connect(self._save_txt)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btns.addWidget(copy_btn)
        btns.addWidget(save_btn)
        btns.addStretch()
        btns.addWidget(close_btn)
        layout.addLayout(btns)

    def _copy(self):
        QApplication.clipboard().setText(self.content)

    def _save_txt(self):
        default_name = f"{sanitize_filename(self.title)}.txt"
        default_path = os.path.join(self.save_dir or os.path.expanduser("~"), default_name)
        path, _ = QFileDialog.getSaveFileName(self, "Save Data as Text File", default_path, "Text Files (*.txt);;All Files (*)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.content)


class MainWindow(QMainWindow):
    _connect_finished = pyqtSignal(bool, str)

    def __init__(self):
        super().__init__()
        self.settings_manager = SettingsManager()
        self.history_manager = HistoryManager()
        self.lang_manager = LanguageManager()

        self.save_dir = self.settings_manager.get("save_dir")
        if not self.save_dir:
            self.save_dir = os.path.join(os.path.expanduser("~"), "Downloads", "LANShare")
        os.makedirs(self.save_dir, exist_ok=True)

        self.lang_manager.language_changed.connect(self.update_ui_text)
        self._connect_finished.connect(self._on_connect_finished)

        self.setWindowTitle(self.lang_manager.get("window_title"))
        icon_path = get_resource_path("app.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        w = self.settings_manager.get("window_width", 1060)
        h = self.settings_manager.get("window_height", 740)
        x = self.settings_manager.get("window_x", 100)
        y = self.settings_manager.get("window_y", 100)
        self.resize(w, h)
        self.move(x, y)
        self.setMinimumSize(980, 680)
        self.setAcceptDrops(True)

        self.sender_app = None
        self.receiver_app = None
        self.md5_worker = None
        self.discovery_worker = None
        self.filenames = []
        self.web_active = False
        self._pending_auto_send = False
        self._is_transferring = False
        self._is_quitting = False

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Header Banner (LANShare branding + live Ethernet/LAN interface status)
        header_frame = QFrame()
        header_frame.setObjectName("headerBanner")
        header_layout = QHBoxLayout(header_frame)
        header_layout.setContentsMargins(14, 8, 14, 8)

        title_col = QVBoxLayout()
        self.banner_title = QLabel("LANShare  |  LAN & Wi-Fi File, Folder & Data Transfer")
        self.banner_title.setStyleSheet("font-size: 15px; font-weight: bold;")
        self.banner_subtitle = QLabel("Direct Ethernet Cable & Local Wi-Fi Transfer  •  No USB or Internet Required")
        self.banner_subtitle.setStyleSheet("font-size: 11px; opacity: 0.8;")
        title_col.addWidget(self.banner_title)
        title_col.addWidget(self.banner_subtitle)
        header_layout.addLayout(title_col)
        header_layout.addStretch()

        self.network_info_label = QLabel("")
        self.network_info_label.setStyleSheet("font-size: 12px; font-family: Consolas, monospace;")
        header_layout.addWidget(self.network_info_label)
        main_layout.addWidget(header_frame)

        # Main Tabs
        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs)

        # Corner Controls (Refresh, Language, Theme)
        corner_widget = QWidget()
        corner_layout = QHBoxLayout(corner_widget)
        corner_layout.setContentsMargins(0, 0, 6, 0)
        corner_layout.setSpacing(8)

        refresh_btn = QPushButton("↻")
        refresh_btn.setToolTip("Refresh App (Reset State)")
        refresh_btn.setFixedSize(30, 28)
        refresh_btn.clicked.connect(self.on_app_refresh)
        corner_layout.addWidget(refresh_btn)

        self.lang_label = QLabel("Language:")
        corner_layout.addWidget(self.lang_label)
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("English", "en")
        self.lang_combo.addItem("Русский", "ru")
        self.lang_combo.addItem("Қазақша", "kk")
        current_lang = self.settings_manager.get("language", "en")
        index = self.lang_combo.findData(current_lang)
        if index >= 0:
            self.lang_combo.setCurrentIndex(index)
        self.lang_combo.currentIndexChanged.connect(self.change_language)
        corner_layout.addWidget(self.lang_combo)

        self.theme_btn = QPushButton("Toggle Theme")
        self.theme_btn.clicked.connect(self.toggle_theme)
        corner_layout.addWidget(self.theme_btn)

        self.tabs.setCornerWidget(corner_widget, Qt.Corner.TopRightCorner)

        # System Tray
        self.tray_icon = QSystemTrayIcon(self)
        if os.path.exists(icon_path):
            self.tray_icon.setIcon(QIcon(icon_path))
        else:
            self.tray_icon.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        tray_menu = QMenu()
        restore_action = QAction("Restore LANShare", self)
        restore_action.triggered.connect(self.showNormal)
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.quit_app)
        tray_menu.addAction(restore_action)
        tray_menu.addAction(quit_action)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()
        self.tray_icon.activated.connect(lambda reason: self.on_tray_icon_activated(reason))

        # Build Tabs
        self._build_send_tab()
        self._build_receive_tab()
        self._build_history_tab()
        self._build_mobile_tab()

        # Theme & Language
        self.current_theme = self.settings_manager.get("theme", "dark")
        self.apply_theme()
        self.lang_manager.set_language(self.settings_manager.get("language", "en"))
        self.update_ui_text()
        self.update_network_banner()

        # Timers: Network info refresh + Auto-discovery
        self.net_timer = QTimer(self)
        self.net_timer.timeout.connect(self.update_network_banner)
        self.net_timer.start(5000)

        self.discovery_timer = QTimer(self)
        self.discovery_timer.timeout.connect(self._auto_refresh_peers)
        self.discovery_timer.start(4000)

        # Plug-and-play startup: auto-start receiver & run initial LAN scan
        QTimer.singleShot(250, lambda: self.start_receive_clicked(silent=True))
        QTimer.singleShot(500, lambda: self.search_receivers(is_manual=False))

    def _build_send_tab(self):
        send_tab = QWidget()
        send_layout = QVBoxLayout(send_tab)
        send_layout.setContentsMargins(10, 10, 10, 10)
        send_layout.setSpacing(8)

        top_row = QHBoxLayout()

        # Left Column: Files, Folders & Data
        file_col = QVBoxLayout()
        file_btns_row = QHBoxLayout()
        self.file_btn = QPushButton("Select Files")
        self.file_btn.clicked.connect(self.select_files)
        self.folder_btn = QPushButton("Select Folder")
        self.folder_btn.clicked.connect(self.select_folder)
        self.send_data_btn = QPushButton("Send Text / Data")
        self.send_data_btn.clicked.connect(self.send_text_data_clicked)
        self.clear_file_btn = QPushButton("Clear Files")
        self.clear_file_btn.clicked.connect(self.clear_files)
        file_btns_row.addWidget(self.file_btn)
        file_btns_row.addWidget(self.folder_btn)
        file_btns_row.addWidget(self.send_data_btn)
        file_btns_row.addWidget(self.clear_file_btn)
        file_col.addLayout(file_btns_row)

        self.file_table = QTableWidget()
        self.file_table.setColumnCount(4)
        self.file_table.setHorizontalHeaderLabels(["File / Folder", "Size (MB)", "MD5 (Preview)", "Status"])
        self.file_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.file_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.file_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_table.customContextMenuRequested.connect(self.show_sender_file_context_menu)
        file_col.addWidget(self.file_table)

        drop_hint = QLabel("Tip: Drag & drop files or entire folders anywhere into this window.")
        drop_hint.setStyleSheet("font-size: 11px; opacity: 0.75;")
        file_col.addWidget(drop_hint)
        top_row.addLayout(file_col, 3)

        # Right Column: Peer Discovery & Direct Connect
        peer_col = QVBoxLayout()
        peer_header = QHBoxLayout()
        self.discovered_label = QLabel("Connected LAN PCs:")
        self.discovered_label.setStyleSheet("font-weight: bold;")
        peer_header.addWidget(self.discovered_label)
        peer_header.addStretch()
        self.refresh_btn = QPushButton("↻")
        self.refresh_btn.setFixedSize(26, 26)
        self.refresh_btn.setToolTip("Scan LAN")
        self.refresh_btn.clicked.connect(lambda: self.search_receivers(is_manual=True))
        peer_header.addWidget(self.refresh_btn)
        peer_col.addLayout(peer_header)

        self.search_btn = QPushButton("Scan LAN")
        self.search_btn.clicked.connect(lambda: self.search_receivers(is_manual=True))
        peer_col.addWidget(self.search_btn)

        self.receiver_list = QListWidget()
        self.receiver_list.itemSelectionChanged.connect(self.on_peer_selected)
        self.receiver_list.itemDoubleClicked.connect(lambda _: self.connect_to_receiver())
        peer_col.addWidget(self.receiver_list)

        # Optional Direct IP connect (for non-broadcast scenarios)
        direct_row = QHBoxLayout()
        self.direct_ip_input = QLineEdit()
        self.direct_ip_input.setPlaceholderText("Optional Direct IP (e.g. 169.254.1.2:5000)")
        self.direct_connect_btn = QPushButton("Direct Connect")
        self.direct_connect_btn.clicked.connect(self.direct_connect_clicked)
        direct_row.addWidget(self.direct_ip_input)
        direct_row.addWidget(self.direct_connect_btn)
        peer_col.addLayout(direct_row)

        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self.connect_to_receiver)
        self.connect_btn.setEnabled(False)
        peer_col.addWidget(self.connect_btn)

        self.send_btn = QPushButton("Start Direct Transfer")
        self.send_btn.setObjectName("primaryBtn")
        self.send_btn.clicked.connect(self.send_files)
        self.send_btn.setEnabled(False)
        peer_col.addWidget(self.send_btn)

        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.clicked.connect(self.disconnect_sender)
        self.disconnect_btn.setEnabled(False)
        peer_col.addWidget(self.disconnect_btn)

        btn_row = QHBoxLayout()
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.clicked.connect(self.toggle_pause)
        self.pause_btn.setEnabled(False)
        btn_row.addWidget(self.pause_btn)
        self.stop_btn = QPushButton("Cancel Transfer")
        self.stop_btn.clicked.connect(self.stop_sender_transfer)
        self.stop_btn.setEnabled(False)
        btn_row.addWidget(self.stop_btn)
        peer_col.addLayout(btn_row)

        self.selected_peer_label = QLabel("Selected: none")
        peer_col.addWidget(self.selected_peer_label)
        self.connection_status_label = QLabel("Connection: Disconnected")
        self.connection_status_label.setWordWrap(True)
        peer_col.addWidget(self.connection_status_label)

        self.auto_refresh_checkbox = QCheckBox("Auto-discover connected PCs")
        self.auto_refresh_checkbox.setChecked(self.settings_manager.get("auto_refresh", True))
        peer_col.addWidget(self.auto_refresh_checkbox)

        top_row.addLayout(peer_col, 2)
        send_layout.addLayout(top_row)

        opts_row = QHBoxLayout()
        self.compress_check = QCheckBox("Bulk Folder Compress & Send (zip + auto-extract)")
        opts_row.addWidget(self.compress_check)
        opts_row.addStretch()
        send_layout.addLayout(opts_row)

        actions_row = QHBoxLayout()
        self.progress = QProgressBar()
        self.progress_label = QLabel("Progress: 0%")
        self.stats_label = QLabel("Speed: - | ETA: -")
        self.stats_label.setMinimumWidth(280)
        actions_row.addWidget(self.progress, 2)
        actions_row.addWidget(self.progress_label)
        actions_row.addWidget(self.stats_label, 1)
        send_layout.addLayout(actions_row)

        self.tabs.addTab(send_tab, "Send")

    def _build_receive_tab(self):
        receive_tab = QWidget()
        receive_layout = QVBoxLayout(receive_tab)
        receive_layout.setContentsMargins(10, 10, 10, 10)
        receive_layout.setSpacing(8)

        port_row = QHBoxLayout()
        self.listen_port = QLineEdit(str(self.settings_manager.get("listen_port", 5000)))
        self.listen_port.setPlaceholderText("Listen Port (5000)")
        self.listen_port.setMaximumWidth(150)
        port_row.addWidget(self.listen_port)
        self.start_receive_btn = QPushButton("Start Receiving")
        self.start_receive_btn.clicked.connect(lambda: self.start_receive_clicked(silent=False))
        port_row.addWidget(self.start_receive_btn)
        self.stop_receive_btn = QPushButton("Stop Receiving")
        self.stop_receive_btn.clicked.connect(self.stop_receiving)
        self.stop_receive_btn.setEnabled(False)
        port_row.addWidget(self.stop_receive_btn)
        port_row.addStretch()
        receive_layout.addLayout(port_row)

        recv_settings_row = QHBoxLayout()
        self.save_dir_btn = QPushButton("Set Save Folder")
        self.save_dir_btn.clicked.connect(self.choose_save_folder)
        self.open_save_dir_btn = QPushButton("Open Save Folder")
        self.open_save_dir_btn.clicked.connect(lambda: self.open_file_in_os(self.save_dir))
        self.save_dir_display = QLabel(f"Save to: {self.save_dir}")
        self.save_dir_display.setStyleSheet("font-size: 12px; opacity: 0.85;")
        self.auto_accept_checkbox = QCheckBox("Auto-accept & Save automatically")
        self.auto_accept_checkbox.setChecked(self.settings_manager.get("auto_accept", True))
        recv_settings_row.addWidget(self.save_dir_btn)
        recv_settings_row.addWidget(self.open_save_dir_btn)
        recv_settings_row.addWidget(self.save_dir_display, 1)
        recv_settings_row.addWidget(self.auto_accept_checkbox)
        receive_layout.addLayout(recv_settings_row)

        self.received_files_label = QLabel("Received Files & Folders:")
        receive_layout.addWidget(self.received_files_label)

        self.received_files_table = QTableWidget()
        self.received_files_table.setColumnCount(4)
        self.received_files_table.setHorizontalHeaderLabels(["File / Folder", "Size (MB)", "Saved Path", "Status"])
        self.received_files_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.received_files_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.received_files_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.received_files_table.customContextMenuRequested.connect(self.show_receiver_file_context_menu)
        receive_layout.addWidget(self.received_files_table)

        recv_progress_row = QHBoxLayout()
        self.transfer_progress_label = QLabel("Transfer Progress:")
        self.receiver_progress = QProgressBar()
        self.receiver_progress_label = QLabel("Progress: 0%")
        self.receiver_stats_label = QLabel("Speed: - | ETA: -")
        self.receiver_stats_label.setMinimumWidth(260)
        self.pause_recv_btn = QPushButton("Pause")
        self.pause_recv_btn.clicked.connect(self.toggle_receiver_pause)
        self.pause_recv_btn.setEnabled(False)
        self.stop_recv_btn = QPushButton("Cancel Transfer")
        self.stop_recv_btn.clicked.connect(self.stop_receiver_transfer)
        self.stop_recv_btn.setEnabled(False)
        recv_progress_row.addWidget(self.transfer_progress_label)
        recv_progress_row.addWidget(self.receiver_progress, 2)
        recv_progress_row.addWidget(self.receiver_progress_label)
        recv_progress_row.addWidget(self.receiver_stats_label, 1)
        recv_progress_row.addWidget(self.pause_recv_btn)
        recv_progress_row.addWidget(self.stop_recv_btn)
        receive_layout.addLayout(recv_progress_row)

        self.receiver_info_label = QLabel("Listening for incoming LAN transfers...")
        receive_layout.addWidget(self.receiver_info_label)
        self.tabs.addTab(receive_tab, "Receive")

    def _build_history_tab(self):
        history_tab = QWidget()
        history_layout = QVBoxLayout(history_tab)
        history_layout.setContentsMargins(10, 10, 10, 10)
        history_layout.setSpacing(8)

        self.history_table = QTableWidget()
        self.history_table.setColumnCount(7)
        self.history_table.setHorizontalHeaderLabels(["Time", "Type", "File / Folder", "Size (MB)", "Peer", "Speed", "Status"])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history_table.customContextMenuRequested.connect(self.show_history_context_menu)
        history_layout.addWidget(self.history_table)

        hist_btns = QHBoxLayout()
        self.export_history_btn = QPushButton("Export CSV")
        self.export_history_btn.clicked.connect(self.export_history_csv)
        self.clear_history_btn = QPushButton("Clear History")
        self.clear_history_btn.clicked.connect(self.clear_history)
        hist_btns.addWidget(self.export_history_btn)
        hist_btns.addStretch()
        hist_btns.addWidget(self.clear_history_btn)
        history_layout.addLayout(hist_btns)

        self.tabs.addTab(history_tab, "History")
        self.populate_history_table()

    def _build_mobile_tab(self):
        mobile_tab = QWidget()
        mobile_layout = QVBoxLayout(mobile_tab)
        mobile_layout.setContentsMargins(10, 10, 10, 10)
        mobile_layout.setSpacing(8)

        info_box = QWidget()
        info_box.setObjectName("infoBox")
        info_layout = QVBoxLayout(info_box)

        self.web_status_label = QLabel("Mobile Server: Stopped")
        self.web_status_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #fff;")
        self.web_url_label = QLabel("URL: -")
        self.web_url_label.setStyleSheet("font-size: 14px; color: #aaa;")
        info_layout.addWidget(self.web_status_label)
        info_layout.addWidget(self.web_url_label)

        otp_layout = QHBoxLayout()
        self.otp_label = QLabel("Connection Code:")
        self.otp_display = QLabel("-")
        otp_layout.addWidget(self.otp_label)
        otp_layout.addWidget(self.otp_display)
        otp_layout.addStretch()
        info_layout.addLayout(otp_layout)
        mobile_layout.addWidget(info_box)

        controls_layout = QHBoxLayout()
        self.start_web_btn = QPushButton("Start Mobile Server")
        self.start_web_btn.setMinimumHeight(38)
        self.start_web_btn.clicked.connect(self.start_web_server)
        self.stop_web_btn = QPushButton("Stop Server")
        self.stop_web_btn.setMinimumHeight(38)
        self.stop_web_btn.clicked.connect(self.stop_web_server)
        self.stop_web_btn.setEnabled(False)
        self.reset_code_btn = QPushButton("Reset Code")
        self.reset_code_btn.setMinimumHeight(38)
        self.reset_code_btn.clicked.connect(self.reset_otp_code)
        self.reset_code_btn.setEnabled(False)
        controls_layout.addWidget(self.start_web_btn)
        controls_layout.addWidget(self.stop_web_btn)
        controls_layout.addWidget(self.reset_code_btn)
        mobile_layout.addLayout(controls_layout)

        shortcuts_layout = QHBoxLayout()
        self.set_folder_btn = QPushButton("Set Shared Folder")
        self.set_folder_btn.clicked.connect(self.choose_save_folder)
        self.share_files_btn = QPushButton("Share Files to Mobile...")
        self.share_files_btn.clicked.connect(self.share_files_to_mobile)
        shortcuts_layout.addWidget(self.set_folder_btn)
        shortcuts_layout.addWidget(self.share_files_btn)
        mobile_layout.addLayout(shortcuts_layout)

        self.devices_count_label = QLabel(f"Authorized Devices (0/{MAX_CONNECTIONS})")
        self.devices_count_label.setStyleSheet("font-weight: bold; margin-top: 6px;")
        mobile_layout.addWidget(self.devices_count_label)

        self.devices_list = QListWidget()
        self.devices_list.setMaximumHeight(90)
        mobile_layout.addWidget(self.devices_list)

        self.mobile_folder_info_label = QLabel("Files in your Shared Folder are visible to mobile.")
        self.mobile_folder_info_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mobile_layout.addWidget(self.mobile_folder_info_label)

        stats_layout = QVBoxLayout()
        self.folder_path_label = QLabel(self.save_dir)
        self.folder_path_label.setWordWrap(True)
        self.folder_stats_label = QLabel("Loading stats...")
        stats_layout.addWidget(self.folder_path_label)
        stats_layout.addWidget(self.folder_stats_label)
        mobile_layout.addLayout(stats_layout)

        self.mobile_history_label = QLabel("Mobile Transfer History")
        self.mobile_history_label.setStyleSheet("font-weight: bold; margin-top: 6px;")
        mobile_layout.addWidget(self.mobile_history_label)

        self.mobile_history_table = QTableWidget()
        self.mobile_history_table.setColumnCount(4)
        self.mobile_history_table.setHorizontalHeaderLabels(["Type", "File", "Size", "Time"])
        self.mobile_history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.mobile_history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.mobile_history_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.mobile_history_table.customContextMenuRequested.connect(self.show_mobile_context_menu)
        mobile_layout.addWidget(self.mobile_history_table)

        self.clear_mobile_hist_btn = QPushButton("Clear Mobile History")
        self.clear_mobile_hist_btn.clicked.connect(self.clear_mobile_history)
        mobile_layout.addWidget(self.clear_mobile_hist_btn)

        self.update_folder_info()
        self.load_mobile_history()
        self.tabs.addTab(mobile_tab, "Mobile")

    def update_network_banner(self):
        pc_name = platform.node() or "This PC"
        ifaces = get_active_ipv4_interfaces()
        if ifaces:
            ip_summary = ", ".join(f"{i['name']}: {i['ip']}" for i in ifaces[:3])
            if len(ifaces) > 3:
                ip_summary += f" (+{len(ifaces) - 3})"
        else:
            ip_summary = get_local_ip()
        self.network_info_label.setText(f"PC: {pc_name}  |  {ip_summary}")

    def change_language(self, index):
        lang_code = self.lang_combo.currentData()
        self.lang_manager.set_language(lang_code)
        self.settings_manager.set("language", lang_code)
        self.update_ui_text()

    def toggle_theme(self):
        self.current_theme = "light" if self.current_theme == "dark" else "dark"
        self.settings_manager.set("theme", self.current_theme)
        self.apply_theme()
        self.update_ui_text()

    def apply_theme(self):
        if self.current_theme == "light":
            self.setStyleSheet(LIGHT_THEME)
            self._set_title_bar_color(dark=False)
            if hasattr(self, "web_status_label"):
                self.findChild(QWidget, "infoBox").setStyleSheet(
                    "background-color: #ffffff; border: 1px solid #c5cbd6; border-radius: 8px; padding: 10px;"
                )
                self.web_status_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #1a1d24;")
                self.web_url_label.setStyleSheet("font-size: 14px; color: #555;")
                self.folder_stats_label.setStyleSheet("font-weight: bold; color: #1a1d24;")
                self.folder_path_label.setStyleSheet("color: #555; font-size: 12px;")
                self.otp_label.setStyleSheet("font-size: 12px; color: #555;")
                self.otp_display.setStyleSheet("font-size: 24px; font-weight: bold; color: #2e7d32; letter-spacing: 5px; font-family: monospace;")
        else:
            self.setStyleSheet(DARK_THEME)
            self._set_title_bar_color(dark=True)
            if hasattr(self, "web_status_label"):
                self.findChild(QWidget, "infoBox").setStyleSheet(
                    "background-color: #232730; border-radius: 8px; border: 1px solid #3a4150; padding: 10px;"
                )
                self.web_status_label.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
                self.web_url_label.setStyleSheet("font-size: 14px; color: #cbd5e1;")
                self.folder_stats_label.setStyleSheet("font-weight: bold; color: #ffffff;")
                self.folder_path_label.setStyleSheet("color: #9ca3af; font-size: 12px;")
                self.otp_label.setStyleSheet("font-size: 12px; color: #9ca3af;")
                self.otp_display.setStyleSheet("font-size: 24px; font-weight: bold; color: #4CAF50; letter-spacing: 5px; font-family: monospace;")

    def _set_title_bar_color(self, dark=True):
        try:
            hwnd = int(self.winId())
            windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, byref(c_int(1 if dark else 0)), 4)
        except Exception:
            pass

    def update_ui_text(self):
        _ = self.lang_manager.get
        self.setWindowTitle(_("window_title"))
        self.lang_label.setText(_("label_language"))
        self.file_btn.setText(_("select_files"))
        self.folder_btn.setText(_("select_folder"))
        self.send_data_btn.setText(_("send_data_btn"))
        self.clear_file_btn.setText(_("clear_files"))
        self.file_table.setHorizontalHeaderLabels([
            _("header_filename"), _("header_size"), _("header_md5"), _("header_status")
        ])
        self.discovered_label.setText(_("discovered_receivers"))
        self.refresh_btn.setToolTip(_("search_receivers"))
        if self.search_btn.isEnabled():
            self.search_btn.setText(_("search_receivers"))
        self.direct_ip_input.setPlaceholderText(_("direct_ip_placeholder"))
        self.direct_connect_btn.setText(_("direct_connect_btn"))
        self.connect_btn.setText(_("connect"))
        self.send_btn.setText(_("send"))
        self.disconnect_btn.setText(_("disconnect"))
        self.stop_btn.setText(_("cancel_transfer"))
        self.auto_refresh_checkbox.setText(_("auto_refresh"))
        self.compress_check.setText(_("enable_compression"))

        self.tabs.setTabText(0, _("tab_send"))
        self.tabs.setTabText(1, _("tab_receive"))
        self.tabs.setTabText(2, _("tab_history"))
        self.tabs.setTabText(3, _("tab_mobile"))

        self.listen_port.setPlaceholderText(_("listen_port_placeholder"))
        self.start_receive_btn.setText(_("start_receiving"))
        self.stop_receive_btn.setText(_("stop_receiving"))
        self.save_dir_btn.setText(_("set_save_folder"))
        self.auto_accept_checkbox.setText(_("auto_accept"))
        self.received_files_label.setText(_("received_files_label"))
        self.transfer_progress_label.setText(_("transfer_progress_label"))
        self.received_files_table.setHorizontalHeaderLabels([
            _("header_filename"), _("header_size"), _("header_path"), _("header_status")
        ])
        self.stop_recv_btn.setText(_("cancel_transfer"))

        self.history_table.setHorizontalHeaderLabels([
            _("header_timestamp"), _("header_direction"), _("header_filename"),
            _("header_size"), _("header_peer"), _("header_speed"), _("header_status")
        ])
        self.export_history_btn.setText(_("btn_export_history"))
        self.clear_history_btn.setText(_("btn_clear_history"))

        self.theme_btn.setText(_("mode_light") if self.current_theme == "dark" else _("mode_dark"))
        self.populate_history_table()
        self.load_mobile_history()
        self.mobile_history_table.setHorizontalHeaderLabels([
            _("header_mobile_type"), _("header_mobile_file"), _("header_mobile_size"), _("header_mobile_time")
        ])
        self.start_web_btn.setText(_("btn_start_mobile"))
        self.stop_web_btn.setText(_("btn_stop_mobile"))
        self.set_folder_btn.setText(_("btn_set_shared"))
        self.share_files_btn.setText(_("btn_share_files"))
        self.mobile_folder_info_label.setText(_("mobile_folder_info"))
        self.mobile_history_label.setText(_("mobile_hist_label"))
        self.clear_mobile_hist_btn.setText(_("btn_clear_mobile"))
        self.otp_label.setText(_("mobile_auth_code"))
        self.reset_code_btn.setText(_("btn_reset_code"))
        self.update_devices_count()

    def on_app_refresh(self):
        """Reset sender/UI state cleanly while keeping receiver active."""
        self.disconnect_sender()
        self.clear_files()
        self.receiver_list.clear()
        self.selected_peer_label.setText(self.lang_manager.get("selected_none"))
        self.connection_status_label.setText(self.lang_manager.get("connection_disconnected"))
        self.progress.setValue(0)
        self.progress_label.setText(f"{self.lang_manager.get('progress_prefix')}0%")
        self.stats_label.setText("Speed: - | ETA: -")
        self.received_files_table.setRowCount(0)
        self.receiver_progress.setValue(0)
        self.receiver_progress_label.setText(f"{self.lang_manager.get('progress_prefix')}0%")
        self.receiver_stats_label.setText("Speed: - | ETA: -")
        self.search_receivers(is_manual=False)
        QMessageBox.information(self, self.lang_manager.get("msg_app_refreshed"), self.lang_manager.get("msg_app_refreshed_body"))

    # ---------- File & Folder Selection ----------
    def select_files(self):
        new_files, _ = QFileDialog.getOpenFileNames(self, self.lang_manager.get("select_files"))
        if new_files:
            self.add_files(new_files)

    def select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, self.lang_manager.get("select_folder"))
        if folder:
            self.add_files([folder])

    def get_dir_stats(self, start_path):
        total_size = 0
        file_count = 0
        try:
            for dirpath, _, filenames in os.walk(start_path):
                for f in filenames:
                    fp = os.path.join(dirpath, f)
                    if not os.path.islink(fp):
                        total_size += os.path.getsize(fp)
                        file_count += 1
        except Exception as e:
            logging.error(f"Error calculating dir size: {e}")
        return total_size, file_count

    def add_files(self, new_files):
        if len(self.filenames) + len(new_files) > 10000:
            QMessageBox.warning(self, self.lang_manager.get("msg_limit_reached"), self.lang_manager.get("msg_limit_reached_body"))
            return

        existing_statuses = {}
        for row in range(self.file_table.rowCount()):
            name_item = self.file_table.item(row, 0)
            status_item = self.file_table.item(row, 3)
            if name_item and status_item:
                key = name_item.data(Qt.ItemDataRole.UserRole) or name_item.text()
                existing_statuses[key] = status_item.text()

        existing = set(self.filenames)
        for f in new_files:
            if f not in existing and os.path.exists(f):
                self.filenames.append(f)
                existing.add(f)

        self.file_table.setRowCount(0)
        for filepath in self.filenames:
            base_name = os.path.basename(os.path.abspath(filepath))
            row = self.file_table.rowCount()
            self.file_table.insertRow(row)

            if os.path.isdir(filepath):
                total_bytes, count = self.get_dir_stats(filepath)
                size_mb = total_bytes / (1024 * 1024)
                display_name = f"📁 {base_name} ({count} files)"
            else:
                size_mb = os.path.getsize(filepath) / (1024 * 1024)
                display_name = base_name

            name_item = QTableWidgetItem(display_name)
            name_item.setData(Qt.ItemDataRole.UserRole, filepath)
            name_item.setData(Qt.ItemDataRole.UserRole + 1, base_name)
            name_item.setToolTip(filepath)
            self.file_table.setItem(row, 0, name_item)
            self.file_table.setItem(row, 1, QTableWidgetItem(f"{size_mb:.2f}"))

            calc_text = "Folder" if os.path.isdir(filepath) else self.lang_manager.get("status_calculating")
            calc_item = QTableWidgetItem(calc_text)
            self.file_table.setItem(row, 2, calc_item)

            status = existing_statuses.get(filepath, self.lang_manager.get("status_pending"))
            status_widget = QTableWidgetItem(status)
            if status.lower() in ("sent", "complete", "success"):
                status_widget.setBackground(Qt.GlobalColor.darkGreen)
            self.file_table.setItem(row, 3, status_widget)

        if self.md5_worker and self.md5_worker.isRunning():
            self.md5_worker.cancel()
            self.md5_worker.wait(500)
        self.md5_worker = MD5Worker(self.filenames)
        self.md5_worker.md5_calculated.connect(self.on_md5_calculated)
        self.md5_worker.start()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        files = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if files:
            self.tabs.setCurrentIndex(0)
            self.add_files(files)

    def clear_files(self):
        self.filenames = []
        self.file_table.setRowCount(0)
        if self.md5_worker and self.md5_worker.isRunning():
            self.md5_worker.cancel()

    def on_md5_calculated(self, filepath, md5_hash):
        for row in range(self.file_table.rowCount()):
            item = self.file_table.item(row, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == filepath:
                preview = md5_hash if md5_hash in ("Folder", "Error") else md5_hash[:10]
                self.file_table.setItem(row, 2, QTableWidgetItem(preview))
                break

    # ---------- Asynchronous LAN Discovery ----------
    def search_receivers(self, is_manual=True):
        if self.discovery_worker and self.discovery_worker.isRunning():
            return
        if is_manual:
            self.search_btn.setText(self.lang_manager.get("searching"))
            self.search_btn.setEnabled(False)
        self.discovery_worker = DiscoveryWorker(timeout=2.0, is_manual=is_manual)
        self.discovery_worker.peers_found.connect(self._on_peers_found)
        self.discovery_worker.start()

    def _on_peers_found(self, peers, is_manual):
        self.search_btn.setText(self.lang_manager.get("search_receivers"))
        self.search_btn.setEnabled(True)
        self._populate_peers(peers, is_manual=is_manual)

    def _populate_peers(self, peers, is_manual=False):
        selected_key = None
        sel = self.receiver_list.selectedItems()
        if sel:
            data = sel[0].data(Qt.ItemDataRole.UserRole)
            if data:
                selected_key = (data[0], data[1])

        existing = {}
        for i in range(self.receiver_list.count()):
            data = self.receiver_list.item(i).data(Qt.ItemDataRole.UserRole)
            if data:
                existing[(data[0], data[1])] = i

        for peer in peers:
            ip, port, hostname = peer["ip"], peer["port"], peer["hostname"]
            link = peer.get("link", "LAN")
            key = (ip, port)
            base_label = f"{hostname}  ({ip}:{port})" if hostname and hostname != ip else f"{ip}:{port}"
            label = f"{base_label}  [{link}]"
            if key not in existing:
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, (ip, port, hostname))
                self.receiver_list.addItem(item)
            else:
                item = self.receiver_list.item(existing[key])
                item.setText(label)
                item.setData(Qt.ItemDataRole.UserRole, (ip, port, hostname))

        if selected_key:
            for i in range(self.receiver_list.count()):
                data = self.receiver_list.item(i).data(Qt.ItemDataRole.UserRole)
                if data and (data[0], data[1]) == selected_key:
                    self.receiver_list.setCurrentRow(i)
                    break

        # Enable Send button when at least a receiver is selected (one-click connect+send!)
        if self.receiver_list.count() > 0 and not self.receiver_list.selectedItems():
            self.receiver_list.setCurrentRow(0)

        if is_manual and self.receiver_list.count() == 0:
            self.connection_status_label.setText(
                "Connection: No PCs found. Connect via Ethernet cable or same Wi-Fi, open LANShare on receiver, and run fix_firewall.ps1 if blocked."
            )

    def _auto_refresh_peers(self):
        self.update_folder_info()
        if not self.auto_refresh_checkbox.isChecked():
            return
        if self._is_transferring or (self.sender_app and self.sender_app.connected):
            return
        if self.tabs.currentIndex() == 0:
            self.search_receivers(is_manual=False)

    def on_peer_selected(self):
        sel = self.receiver_list.selectedItems()
        if not sel:
            self.selected_peer_label.setText(self.lang_manager.get("selected_none"))
            if not (self.sender_app and self.sender_app.connected):
                self.connect_btn.setEnabled(False)
                self.send_btn.setEnabled(False)
            return
        ip, port, hostname = sel[0].data(Qt.ItemDataRole.UserRole)
        self.selected_peer_label.setText(f"{self.lang_manager.get('selected_prefix')}{hostname} ({ip}:{port})")
        if not (self.sender_app and self.sender_app.connected):
            self.connect_btn.setEnabled(True)
            self.send_btn.setEnabled(True)

    # ---------- Connect & Direct Transfer ----------
    def direct_connect_clicked(self):
        raw = self.direct_ip_input.text().strip()
        if not raw:
            QMessageBox.warning(self, "Direct Connect", "Enter receiver IP (e.g. 169.254.1.2 or 192.168.1.10:5000).")
            return
        if ":" in raw:
            ip, port_str = raw.rsplit(":", 1)
            try:
                port = int(port_str)
            except ValueError:
                QMessageBox.warning(self, self.lang_manager.get("msg_invalid_port"), self.lang_manager.get("msg_invalid_port_body"))
                return
        else:
            ip, port = raw, 5000
        self._start_connect(ip.strip(), port, ip.strip())

    def connect_to_receiver(self):
        sel = self.receiver_list.selectedItems()
        if not sel:
            QMessageBox.warning(self, self.lang_manager.get("msg_no_receiver"), self.lang_manager.get("msg_no_receiver_body"))
            return
        ip, port, hostname = sel[0].data(Qt.ItemDataRole.UserRole)
        self._start_connect(ip, port, hostname)

    def _start_connect(self, ip, port, hostname=""):
        if self.sender_app and self.sender_app.connected:
            QMessageBox.warning(self, self.lang_manager.get("msg_already_connected"), self.lang_manager.get("msg_already_connected_body"))
            return
        compress = self.compress_check.isChecked()
        self.sender_app = P2PApp("send", port=0, compress=compress)
        self._connect_sender_signals(self.sender_app)
        sender_name = platform.node() or "Sender"
        self.connect_btn.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.connection_status_label.setText(self.lang_manager.get("connection_connecting").format(f"{ip}:{port}"))

        def _worker():
            ok = self.sender_app.connect(ip, port, sender_name)
            self._connect_finished.emit(ok, f"{hostname or ip} ({ip}:{port})")

        threading.Thread(target=_worker, daemon=True).start()

    def _on_connect_finished(self, ok, target_desc):
        if ok:
            self.connect_btn.setEnabled(False)
            self.send_btn.setEnabled(True)
            self.disconnect_btn.setEnabled(True)
            self.selected_peer_label.setText(f"{self.lang_manager.get('selected_prefix')}{target_desc}")
            if self._pending_auto_send:
                self._pending_auto_send = False
                self.send_files()
        else:
            self._pending_auto_send = False
            self.connect_btn.setEnabled(bool(self.receiver_list.selectedItems()))
            self.send_btn.setEnabled(bool(self.receiver_list.selectedItems()))
            self.disconnect_btn.setEnabled(False)

    def send_text_data_clicked(self):
        if not self.sender_app or not self.sender_app.connected:
            QMessageBox.warning(self, self.lang_manager.get("msg_not_connected"), "Please connect to a receiver first to send text/data.")
            return
        if self._is_transferring:
            QMessageBox.warning(self, "Busy", "Wait for the active file transfer to finish first.")
            return
        dlg = SendDataDialog(self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            title, text = dlg.get_data()
            if not text:
                return
            try:
                byte_len = self.sender_app.send_text_data(text, title=title)
                peer = self.selected_peer_label.text().replace(self.lang_manager.get("selected_prefix"), "")
                self.log_history_entry("Send", f"[Data] {title}", f"{byte_len / 1024:.2f} KB", peer, "Success", speed="Instant")
                QMessageBox.information(self, "Data Sent", f"Sent '{title}' ({byte_len} bytes) over LAN.")
            except Exception as e:
                self.show_error(str(e))

    def send_files(self):
        if not self.filenames:
            QMessageBox.warning(self, self.lang_manager.get("msg_no_files"), self.lang_manager.get("msg_no_files_body"))
            return

        if not self.sender_app or not self.sender_app.connected:
            sel = self.receiver_list.selectedItems()
            if not sel:
                QMessageBox.warning(self, self.lang_manager.get("msg_not_connected"), self.lang_manager.get("msg_not_connected_body"))
                return
            self._pending_auto_send = True
            self.connect_to_receiver()
            return

        pending_files = []
        for row in range(self.file_table.rowCount()):
            name_item = self.file_table.item(row, 0)
            status_item = self.file_table.item(row, 3)
            if name_item and status_item:
                text = status_item.text().lower()
                if "sent" not in text and "complete" not in text and "already" not in text:
                    fp = name_item.data(Qt.ItemDataRole.UserRole)
                    if fp:
                        pending_files.append(fp)

        if not pending_files:
            QMessageBox.information(self, self.lang_manager.get("msg_all_sent"), self.lang_manager.get("msg_all_sent_body"))
            return

        # Sync compression checkbox before transfer
        self.sender_app.compress = self.compress_check.isChecked()
        self._is_transferring = True
        self.stop_btn.setEnabled(True)
        self.pause_btn.setEnabled(True)
        self.send_btn.setEnabled(False)
        self.progress.setValue(0)
        self.progress_label.setText(f"{self.lang_manager.get('progress_prefix')}0%")
        self.stats_label.setText("Speed: Starting... | ETA: -")
        threading.Thread(
            target=self.sender_app.send_files,
            args=(None, None, pending_files, None, True),
            daemon=True,
        ).start()

    def disconnect_sender(self):
        self._pending_auto_send = False
        self._is_transferring = False
        if self.sender_app:
            self.sender_app.disconnect()
            self.sender_app = None
        self.send_btn.setEnabled(bool(self.receiver_list.selectedItems()))
        self.stop_btn.setEnabled(False)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText(self.lang_manager.get("pause"))
        self.disconnect_btn.setEnabled(False)
        self.connect_btn.setEnabled(bool(self.receiver_list.selectedItems()))
        self.connection_status_label.setText(self.lang_manager.get("connection_disconnected"))

    def toggle_pause(self):
        if self.sender_app:
            if not self.sender_app.paused:
                self.sender_app.pause_transfer()
                self.pause_btn.setText(self.lang_manager.get("resume"))
            else:
                self.sender_app.resume_transfer()
                self.pause_btn.setText(self.lang_manager.get("pause"))

    def stop_sender_transfer(self):
        self._is_transferring = False
        if self.sender_app:
            self.sender_app.stop_transfer()
        self.stop_btn.setEnabled(False)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText(self.lang_manager.get("pause"))
        self.send_btn.setEnabled(True)
        for row in range(self.file_table.rowCount()):
            status_item = self.file_table.item(row, 3)
            if status_item and ("sending" in status_item.text().lower() or "resuming" in status_item.text().lower()):
                self.file_table.setItem(row, 3, QTableWidgetItem(self.lang_manager.get("status_pending")))

    # ---------- Receiver Controls ----------
    def start_receive_clicked(self, silent=False):
        try:
            port = int(self.listen_port.text() or "5000")
            if not (1 <= port <= 65535):
                raise ValueError("Invalid port")
            if self.receiver_app:
                if not silent:
                    QMessageBox.warning(self, "Already Receiving", "Receiver is already running.")
                return
            self.settings_manager.set("listen_port", port)
            self.receiver_app = P2PApp("receive", port=port, compress=True, save_dir=self.save_dir)
            self._connect_receiver_signals(self.receiver_app)
            threading.Thread(target=self.receiver_app.start, daemon=True).start()
            self.start_receive_btn.setEnabled(False)
            self.stop_receive_btn.setEnabled(True)
            local_ip = get_local_ip()
            self.receiver_info_label.setText(f"Receiver Active on {local_ip}:{port} (Auto-discoverable on LAN)")
            if not silent:
                QMessageBox.information(self, "Receiver Started", f"Listening on {local_ip}:{port}\nAnnouncing presence on LAN.")
        except ValueError:
            if not silent:
                QMessageBox.warning(self, self.lang_manager.get("msg_invalid_port"), self.lang_manager.get("msg_invalid_port_body"))
        except Exception as e:
            if not silent:
                self.show_error(str(e))

    def stop_receiving(self):
        if self.receiver_app:
            self.receiver_app.stop()
            self.receiver_app = None
        self.start_receive_btn.setEnabled(True)
        self.stop_receive_btn.setEnabled(False)
        self.receiver_info_label.setText("Receiver stopped.")

    def stop_receiver_transfer(self):
        if self.receiver_app:
            self.receiver_app.stop_transfer()
        self.stop_recv_btn.setEnabled(False)
        self.pause_recv_btn.setEnabled(False)
        self.pause_recv_btn.setText(self.lang_manager.get("pause"))

    def toggle_receiver_pause(self):
        if self.receiver_app:
            if not self.receiver_app.paused:
                self.receiver_app.pause_transfer()
                self.pause_recv_btn.setText(self.lang_manager.get("resume"))
            else:
                self.receiver_app.resume_transfer()
                self.pause_recv_btn.setText(self.lang_manager.get("pause"))

    def on_incoming_connection(self, sender_name, addr):
        self.receiver_info_label.setText(f"Incoming connection from {addr[0]}...")

    def on_connection_request(self, sender_name, p2p_app):
        client_socket = p2p_app._pending_client
        try:
            if self.auto_accept_checkbox.isChecked():
                client_socket.sendall(b"P2P_ACCEPT")
                self.receiver_info_label.setText(f"Auto-accepted connection from {sender_name}")
                p2p_app.transfer_ready.emit(client_socket)
                return

            self.showNormal()
            self.activateWindow()
            self.raise_()
            msg_box = TimedMessageBox(timeout_ms=15000, parent=self)
            msg_box.setWindowTitle(self.lang_manager.get("msg_incoming_conn"))
            msg_box.setText(self.lang_manager.get("msg_incoming_conn_body").format(sender_name))
            msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            msg_box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
            if msg_box.exec() == QMessageBox.StandardButton.Yes:
                client_socket.sendall(b"P2P_ACCEPT")
                self.receiver_info_label.setText(f"Accepted connection from {sender_name}")
                p2p_app.transfer_ready.emit(client_socket)
            else:
                client_socket.sendall(b"P2P_DENY")
                client_socket.close()
                self.receiver_info_label.setText(f"Denied connection from {sender_name}")
        except Exception as e:
            try:
                client_socket.sendall(b"P2P_DENY")
                client_socket.close()
            except Exception:
                pass
            self.show_error(str(e))

    def on_transfer_ready(self, client_socket):
        if self.receiver_app:
            self.stop_recv_btn.setEnabled(True)
            self.pause_recv_btn.setEnabled(True)
            threading.Thread(target=self.receiver_app.start_transfer, args=(client_socket,), daemon=True).start()

    def on_transfer_permission_requested(self, num_files, client_socket):
        if self.auto_accept_checkbox.isChecked():
            self.receiver_info_label.setText(f"Auto-receiving {num_files} file(s) into {self.save_dir}...")
            if self.receiver_app:
                self.receiver_app.submit_permission_response(client_socket, True)
            return
        file_text = "file" if num_files == 1 else "files"
        msg_box = TimedMessageBox(timeout_ms=20000, parent=self)
        msg_box.setWindowTitle(self.lang_manager.get("msg_file_request"))
        msg_box.setText(self.lang_manager.get("msg_file_request_body").format(num_files, file_text))
        msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        approved = msg_box.exec() == QMessageBox.StandardButton.Yes
        self.receiver_info_label.setText(
            f"Receiving {num_files} {file_text}..." if approved else f"Denied transfer of {num_files} {file_text}"
        )
        if self.receiver_app:
            self.receiver_app.submit_permission_response(client_socket, approved)

    def on_data_received(self, sender, title, content):
        self.log_history_entry("Receive", f"[Data] {title}", f"{len(content.encode('utf-8')) / 1024:.2f} KB", sender, "Success", speed="Instant")
        self.show_notification("LANShare Data Received", f"From {sender}: {title}")
        dlg = ReceivedDataDialog(sender, title, content, self.save_dir, self)
        dlg.exec()

    # ---------- Signals & Real-Time Stats ----------
    def _connect_sender_signals(self, app_instance):
        app_instance.progress_updated.connect(self.update_sender_progress)
        app_instance.file_status.connect(self.update_sender_file_status)
        app_instance.file_progress.connect(self.update_sender_file_progress)
        app_instance.error_occurred.connect(self.show_error)
        app_instance.connection_status.connect(self.on_connection_status)
        app_instance.transfer_stats.connect(self.update_sender_stats)
        app_instance.transfer_stats_detail.connect(self.update_sender_stats_detail)
        app_instance.transfer_summary.connect(self.on_sender_transfer_summary)
        app_instance.transfer_completed.connect(self.on_sender_transfer_completed)

    def _connect_receiver_signals(self, app_instance):
        app_instance.progress_updated.connect(self.update_receiver_progress)
        app_instance.file_status.connect(self.update_receiver_file_status)
        app_instance.file_progress.connect(self.update_receiver_file_progress)
        app_instance.error_occurred.connect(self.show_error)
        app_instance.connection_status.connect(self.on_connection_status)
        app_instance.incoming_connection.connect(self.on_incoming_connection)
        app_instance.transfer_stats.connect(self.update_receiver_stats)
        app_instance.transfer_stats_detail.connect(self.update_receiver_stats_detail)
        app_instance.transfer_summary.connect(self.on_receiver_transfer_summary)
        app_instance.connection_requested.connect(self.on_connection_request)
        app_instance.transfer_ready.connect(self.on_transfer_ready)
        app_instance.transfer_completed.connect(self.on_receiver_transfer_completed)
        app_instance.transfer_permission_requested.connect(self.on_transfer_permission_requested)
        app_instance.file_metadata.connect(self.update_receiver_file_metadata)
        app_instance.data_received.connect(self.on_data_received)

    def on_connection_status(self, msg):
        if not msg:
            return
        if any(k in msg for k in ("Receiver", "Incoming", "Accepted", "Denied", "Announcing")):
            self.receiver_info_label.setText(msg)
        if any(k in msg for k in ("Connected to", "Disconnect", "Connection failed", "rejected", "cancelled")):
            self.connection_status_label.setText(f"Connection: {msg}")
            if "Disconnected" in msg or "Connection failed" in msg:
                self._is_transferring = False
                self.send_btn.setEnabled(bool(self.receiver_list.selectedItems()))
                self.stop_btn.setEnabled(False)
                self.pause_btn.setEnabled(False)
                self.disconnect_btn.setEnabled(False)
                self.connect_btn.setEnabled(bool(self.receiver_list.selectedItems()))

    def update_sender_progress(self, value):
        self.progress.setValue(value)
        self.progress_label.setText(f"Progress: {value}%")

    def update_sender_stats(self, speed, eta):
        self.stats_label.setText(f"Speed: {speed} | ETA: {eta}")

    def update_sender_stats_detail(self, detail):
        done_mb = detail["transferred_bytes"] / (1024 * 1024)
        total_mb = detail["total_bytes"] / (1024 * 1024)
        self.stats_label.setText(f"{detail['speed_str']} | ETA: {detail['eta_str']} | {done_mb:.1f}/{total_mb:.1f} MB")

    def on_sender_transfer_summary(self, summary):
        self._last_send_speed = summary.get("avg_speed_str", "-")
        total_mb = summary["total_bytes"] / (1024 * 1024)
        self.stats_label.setText(
            f"Done: {summary['files']} file(s) ({total_mb:.2f} MB) in {summary['elapsed']:.2f}s • Avg {self._last_send_speed}"
        )

    def on_sender_transfer_completed(self):
        self._is_transferring = False
        self.connection_status_label.setText(self.lang_manager.get("connection_transfer_complete"))
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setText(self.lang_manager.get("pause"))
        self.show_notification("LANShare Transfer Complete", "All selected files/folders were sent successfully!")

    def update_receiver_progress(self, value):
        self.receiver_progress.setValue(value)
        self.receiver_progress_label.setText(f"Progress: {value}%")

    def update_receiver_stats(self, speed, eta):
        self.receiver_stats_label.setText(f"Speed: {speed} | ETA: {eta}")

    def update_receiver_stats_detail(self, detail):
        done_mb = detail["transferred_bytes"] / (1024 * 1024)
        total_mb = detail["total_bytes"] / (1024 * 1024)
        self.receiver_stats_label.setText(f"{detail['speed_str']} | ETA: {detail['eta_str']} | {done_mb:.1f}/{total_mb:.1f} MB")

    def on_receiver_transfer_summary(self, summary):
        self._last_recv_speed = summary.get("avg_speed_str", "-")
        total_mb = summary["total_bytes"] / (1024 * 1024)
        self.receiver_stats_label.setText(
            f"Saved: {summary['files']} file(s) ({total_mb:.2f} MB) in {summary['elapsed']:.2f}s • Avg {self._last_recv_speed}"
        )

    def on_receiver_transfer_completed(self):
        self.receiver_info_label.setText(f"Transfer complete! Files saved to {self.save_dir}")
        self.stop_recv_btn.setEnabled(False)
        self.pause_recv_btn.setEnabled(False)
        self.pause_recv_btn.setText(self.lang_manager.get("pause"))
        self.show_notification("LANShare Files Received", f"Saved automatically to {self.save_dir}")

    def update_sender_file_progress(self, filename, percent):
        for row in range(self.file_table.rowCount()):
            item = self.file_table.item(row, 0)
            if item:
                orig_name = item.data(Qt.ItemDataRole.UserRole + 1) or item.text()
                if orig_name == filename or os.path.basename(filename) == orig_name:
                    self.file_table.setItem(row, 3, QTableWidgetItem(f"{percent}%"))
                    break

    def update_receiver_file_progress(self, filename, percent):
        for row in range(self.received_files_table.rowCount()):
            item = self.received_files_table.item(row, 0)
            if item and (item.data(Qt.ItemDataRole.UserRole) or item.text()) == filename:
                self.received_files_table.setItem(row, 3, QTableWidgetItem(f"{percent}%"))
                break

    def update_sender_file_status(self, filename, status):
        for row in range(self.file_table.rowCount()):
            item = self.file_table.item(row, 0)
            if item:
                orig_name = item.data(Qt.ItemDataRole.UserRole + 1) or item.text()
                if orig_name == filename or os.path.basename(filename) == orig_name:
                    status_widget = QTableWidgetItem(status)
                    if status.lower() in ("sent", "complete", "already present"):
                        status_widget.setBackground(Qt.GlobalColor.darkGreen)
                        try:
                            peer = self.selected_peer_label.text().replace(self.lang_manager.get("selected_prefix"), "")
                            size_mb = self.file_table.item(row, 1).text()
                            fp = item.data(Qt.ItemDataRole.UserRole) or ""
                            speed = getattr(self, "_last_send_speed", "-")
                            self.log_history_entry("Send", orig_name, size_mb, peer, "Success", speed=speed, path=fp)
                        except Exception as e:
                            logging.error(f"Failed to log sender history: {e}")
                    self.file_table.setItem(row, 3, status_widget)
                    break

    def update_receiver_file_metadata(self, filename, size_bytes):
        self._add_to_received_files(filename)
        size_mb = size_bytes / (1024 * 1024)
        for row in range(self.received_files_table.rowCount()):
            item = self.received_files_table.item(row, 0)
            if item and (item.data(Qt.ItemDataRole.UserRole) or item.text()) == filename:
                self.received_files_table.setItem(row, 1, QTableWidgetItem(f"{size_mb:.2f}"))
                break

    def update_receiver_file_status(self, filename, status):
        if status.lower() in ("receiving", "received", "extracted", "already present"):
            self._add_to_received_files(filename)
        for row in range(self.received_files_table.rowCount()):
            item = self.received_files_table.item(row, 0)
            if item and (item.data(Qt.ItemDataRole.UserRole) or item.text()) == filename:
                status_widget = QTableWidgetItem(status)
                if status.lower() in ("received", "complete", "extracted", "already present"):
                    status_widget.setBackground(Qt.GlobalColor.darkGreen)
                    try:
                        peer = self.receiver_app.peer_name if self.receiver_app and self.receiver_app.peer_name else "Sender"
                        size_mb = self.received_files_table.item(row, 1).text()
                        path_str = self.received_files_table.item(row, 2).text()
                        speed = getattr(self, "_last_recv_speed", "-")
                        self.log_history_entry("Receive", filename, size_mb, peer, "Success", speed=speed, path=path_str)
                    except Exception as e:
                        logging.error(f"Failed to log receiver history: {e}")
                elif "error" in status.lower():
                    status_widget.setBackground(Qt.GlobalColor.darkRed)
                self.received_files_table.setItem(row, 3, status_widget)
                break

    def _add_to_received_files(self, filename):
        for row in range(self.received_files_table.rowCount()):
            item = self.received_files_table.item(row, 0)
            if item and (item.data(Qt.ItemDataRole.UserRole) or item.text()) == filename:
                return
        row = self.received_files_table.rowCount()
        self.received_files_table.insertRow(row)
        rel_os = filename.replace("/", os.sep)
        file_path = os.path.join(self.save_dir, rel_os) if self.save_dir else rel_os
        name_item = QTableWidgetItem(filename)
        name_item.setData(Qt.ItemDataRole.UserRole, filename)
        self.received_files_table.setItem(row, 0, name_item)
        self.received_files_table.setItem(row, 1, QTableWidgetItem("0.00"))
        self.received_files_table.setItem(row, 2, QTableWidgetItem(file_path))
        self.received_files_table.setItem(row, 3, QTableWidgetItem(self.lang_manager.get("status_receiving")))

    def show_error(self, message):
        if not message:
            return
        self._is_transferring = False
        self.stop_btn.setEnabled(False)
        self.pause_btn.setEnabled(False)
        self.send_btn.setEnabled(bool(self.receiver_list.selectedItems()) or (self.sender_app and self.sender_app.connected))
        QMessageBox.warning(self, "LANShare Error", message)
        logging.error(f"Error shown: {message}")

    def choose_save_folder(self):
        d = QFileDialog.getExistingDirectory(self, self.lang_manager.get("set_save_folder"))
        if d:
            self.save_dir = d
            self.settings_manager.set("save_dir", d)
            self.save_dir_display.setText(f"Save to: {d}")
            if hasattr(self, "web_thread") and self.web_thread and self.web_thread.isRunning():
                self.web_thread.update_directory(self.save_dir)
            if self.receiver_app:
                self.receiver_app.set_save_dir(d)
            self.update_folder_info()
            QMessageBox.information(self, "Save Folder Updated", f"Files will be saved to:\n{d}")

    # ---------- Context Menus ----------
    def show_sender_file_context_menu(self, position):
        self._show_file_context_menu(self.file_table, position, is_sender=True)

    def show_receiver_file_context_menu(self, position):
        self._show_file_context_menu(self.received_files_table, position, is_sender=False)

    def show_history_context_menu(self, position):
        self._show_file_context_menu(self.history_table, position, is_history=True)

    def show_mobile_context_menu(self, position):
        self._show_file_context_menu(self.mobile_history_table, position, is_mobile=True)

    def _show_file_context_menu(self, table_widget, position, is_sender=False, is_history=False, is_mobile=False):
        menu = QMenu()
        open_action = menu.addAction("Open")
        open_dir_action = menu.addAction("Open Containing Folder")
        props_action = menu.addAction("Properties")
        menu.addSeparator()
        delete_list_action = menu.addAction("Remove from List")
        delete_disk_action = None
        if not is_sender and not is_history and not is_mobile:
            delete_disk_action = menu.addAction("Delete from Disk")

        action = menu.exec(table_widget.viewport().mapToGlobal(position))
        if not action:
            return
        selected_rows = table_widget.selectionModel().selectedRows()
        if not selected_rows:
            return
        row = selected_rows[0].row()

        filepath = None
        if is_sender:
            item = table_widget.item(row, 0)
            filepath = item.data(Qt.ItemDataRole.UserRole) if item else None
        elif is_history:
            item = table_widget.item(row, 2)
            filepath = item.data(Qt.ItemDataRole.UserRole) if item else None
            if not filepath and item:
                guess = os.path.join(self.save_dir, item.text().replace("/", os.sep))
                if os.path.exists(guess):
                    filepath = guess
        elif is_mobile:
            file_item = table_widget.item(row, 1)
            filepath = file_item.data(Qt.ItemDataRole.UserRole) if file_item else None
        else:
            path_item = table_widget.item(row, 2)
            filepath = path_item.text() if path_item else None

        if action == open_action:
            if filepath and os.path.exists(filepath):
                self.open_file_in_os(filepath)
            else:
                QMessageBox.warning(self, "Not Found", f"Path not found: {filepath}")
        elif action == open_dir_action:
            folder = filepath if (filepath and os.path.isdir(filepath)) else (os.path.dirname(filepath) if filepath else self.save_dir)
            if folder and os.path.exists(folder):
                self.open_file_in_os(folder)
        elif action == props_action:
            self.show_file_properties(filepath)
        elif action == delete_list_action:
            if is_sender:
                item = table_widget.item(row, 0)
                fp = item.data(Qt.ItemDataRole.UserRole) if item else None
                table_widget.removeRow(row)
                if fp in self.filenames:
                    self.filenames.remove(fp)
            else:
                table_widget.removeRow(row)
                if is_mobile:
                    self.save_mobile_history()
        elif action == delete_disk_action and filepath and os.path.exists(filepath):
            reply = QMessageBox.question(
                self, "Delete File", f"Permanently delete '{os.path.basename(filepath)}'?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.Yes:
                os.remove(filepath)
                table_widget.removeRow(row)

    def open_file_in_os(self, filepath):
        try:
            if filepath:
                os.startfile(os.path.normpath(filepath))
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not open: {e}")

    def show_file_properties(self, filepath):
        if filepath and os.path.exists(filepath):
            name = os.path.basename(filepath)
            if os.path.isdir(filepath):
                total_bytes, count = self.get_dir_stats(filepath)
                size = f"{total_bytes / (1024 * 1024):.2f} MB ({count} files)"
            else:
                size = f"{os.path.getsize(filepath) / (1024 * 1024):.2f} MB ({os.path.getsize(filepath):,} bytes)"
        else:
            name, size = "Unknown", "Unknown"
        QMessageBox.information(self, "Properties", f"Name: {name}\nPath: {filepath or 'Unknown'}\nSize: {size}")

    # ---------- History ----------
    def populate_history_table(self):
        self.history_table.setRowCount(0)
        for entry in self.history_manager.get_history():
            row = self.history_table.rowCount()
            self.history_table.insertRow(row)
            self.history_table.setItem(row, 0, QTableWidgetItem(entry.get("timestamp", "")))
            direction = entry.get("direction", "")
            dir_disp = self.lang_manager.get("direction_send") if direction == "Send" else self.lang_manager.get("direction_receive")
            self.history_table.setItem(row, 1, QTableWidgetItem(dir_disp))

            fname_item = QTableWidgetItem(entry.get("filename", ""))
            if entry.get("path"):
                fname_item.setData(Qt.ItemDataRole.UserRole, entry["path"])
            self.history_table.setItem(row, 2, fname_item)
            self.history_table.setItem(row, 3, QTableWidgetItem(str(entry.get("size_mb", ""))))
            self.history_table.setItem(row, 4, QTableWidgetItem(entry.get("peer", "")))
            self.history_table.setItem(row, 5, QTableWidgetItem(entry.get("speed", "-")))
            self.history_table.setItem(row, 6, QTableWidgetItem(entry.get("status", "")))

    def log_history_entry(self, direction, filename, size_mb, peer, status, speed="-", path=""):
        self.history_manager.add_entry(direction, filename, size_mb, peer, status, speed=speed, path=path)
        self.populate_history_table()

    def clear_history(self):
        self.history_manager.clear_history()
        self.populate_history_table()
        QMessageBox.information(self, self.lang_manager.get("msg_history_cleared"), self.lang_manager.get("msg_history_cleared_body"))

    def export_history_csv(self):
        default_path = os.path.join(self.save_dir or os.path.expanduser("~"), "lanshare_transfer_history.csv")
        csv_path, _ = QFileDialog.getSaveFileName(self, "Export Transfer History", default_path, "CSV Files (*.csv)")
        if csv_path:
            try:
                self.history_manager.export_csv(csv_path)
                QMessageBox.information(self, "Exported", f"History exported to:\n{csv_path}")
            except Exception as e:
                self.show_error(f"Failed to export history: {e}")

    # ---------- Mobile Web Server ----------
    def start_web_server(self):
        if not self.save_dir or not os.path.exists(self.save_dir):
            QMessageBox.warning(self, "Error", "Save directory not set or invalid.")
            return
        current_lang = self.settings_manager.get("language", "en")
        self.web_thread = WebServerThread(self.save_dir, lang_code=current_lang)
        self.web_thread.status_msg.connect(self.update_web_status)
        self.web_thread.error_occurred.connect(self.show_web_error)
        self.web_thread.transfer_log.connect(self.on_web_transfer)
        self.web_thread.otp_generated.connect(self.on_otp_generated)
        self.web_thread.device_connected.connect(self.on_device_connected)
        self.web_thread.start()
        self.start_web_btn.setEnabled(False)
        self.stop_web_btn.setEnabled(True)
        self.reset_code_btn.setEnabled(True)
        self.web_active = True

    def stop_web_server(self):
        if hasattr(self, "web_thread") and self.web_thread:
            self.web_thread.stop()
            self.web_thread.wait()
            self.web_thread = None
        self.start_web_btn.setEnabled(True)
        self.stop_web_btn.setEnabled(False)
        self.reset_code_btn.setEnabled(False)
        self.otp_display.setText("-")
        self.devices_list.clear()
        self.update_devices_count()
        self.web_active = False
        self.web_status_label.setText(self.lang_manager.get("mobile_server_stopped"))
        self.web_url_label.setText("URL: -")

    def update_web_status(self, msg):
        self.web_status_label.setText(msg)
        if "http" in msg:
            url = msg.split(": ", 1)[1]
            self.web_url_label.setText(f"URL: {url}")

    def show_web_error(self, err):
        QMessageBox.critical(self, "Web Server Error", err)
        self.stop_web_server()

    def on_otp_generated(self, otp):
        self.otp_display.setText(otp)

    def on_device_connected(self, ip, device_name):
        self.devices_list.addItem(f"{device_name} ({ip})")
        self.update_devices_count()

    def update_devices_count(self):
        count = self.devices_list.count()
        self.devices_count_label.setText(self.lang_manager.get("mobile_connections").format(count, MAX_CONNECTIONS))

    def reset_otp_code(self):
        if hasattr(self, "web_thread") and self.web_thread:
            new_code = self.web_thread.reset_otp()
            self.devices_list.clear()
            self.update_devices_count()
            QMessageBox.information(self, "Code Reset", f"New Connection Code: {new_code}")

    def on_web_transfer(self, direction, filename, size_mb, peer):
        row = self.mobile_history_table.rowCount()
        self.mobile_history_table.insertRow(row)
        time_str = time.strftime("%H:%M:%S")
        trans_key = "mobile_upload" if "Upload" in direction else "mobile_download"
        if "Sent" in direction or "Send" in direction:
            trans_key = "mobile_sent"
        type_item = QTableWidgetItem(self.lang_manager.get(trans_key))
        type_item.setData(Qt.ItemDataRole.UserRole, trans_key)
        self.mobile_history_table.setItem(row, 0, type_item)
        fname_item = QTableWidgetItem(filename)
        fname_item.setData(Qt.ItemDataRole.UserRole, os.path.join(self.save_dir, filename))
        self.mobile_history_table.setItem(row, 1, fname_item)
        self.mobile_history_table.setItem(row, 2, QTableWidgetItem(f"{size_mb:.2f} MB"))
        self.mobile_history_table.setItem(row, 3, QTableWidgetItem(time_str))
        self.save_mobile_history()
        self.update_folder_info()
        self.show_notification(f"{direction} Complete", f"{filename} ({size_mb:.2f} MB)")

    def share_files_to_mobile(self):
        if not self.save_dir or not os.path.exists(self.save_dir):
            QMessageBox.warning(self, "Error", "Please set a Shared Folder first.")
            return
        files, _ = QFileDialog.getOpenFileNames(self, "Select Files to Share")
        if not files:
            return
        recipients = ["*"]
        if self.web_active and self.web_thread:
            devices = self.web_thread.get_authorized_devices()
            if devices:
                dialog = RecipientSelectionDialog(devices, self.lang_manager, self)
                if dialog.exec() == QDialog.DialogCode.Accepted:
                    recipients = dialog.get_selected_recipients()
                else:
                    return
        count = 0
        skipped = []
        for file_path in files:
            try:
                dest_path = os.path.join(self.save_dir, os.path.basename(file_path))
                if os.path.exists(dest_path):
                    skipped.append(os.path.basename(file_path))
                    continue
                shutil.copy2(file_path, self.save_dir)
                count += 1
                fname = os.path.basename(file_path)
                fsize = os.path.getsize(file_path) / (1024 * 1024)
                row = self.mobile_history_table.rowCount()
                self.mobile_history_table.insertRow(row)
                type_item = QTableWidgetItem(self.lang_manager.get("mobile_sent"))
                type_item.setData(Qt.ItemDataRole.UserRole, "mobile_sent")
                self.mobile_history_table.setItem(row, 0, type_item)
                fname_item = QTableWidgetItem(fname)
                fname_item.setData(Qt.ItemDataRole.UserRole, file_path)
                self.mobile_history_table.setItem(row, 1, fname_item)
                self.mobile_history_table.setItem(row, 2, QTableWidgetItem(f"{fsize:.2f} MB"))
                self.mobile_history_table.setItem(row, 3, QTableWidgetItem(time.strftime("%H:%M:%S")))
                if self.web_active and self.web_thread:
                    self.web_thread.set_file_recipients(fname, recipients)
                    self.web_thread.add_share_history(fname, fsize, recipients)
            except Exception as e:
                QMessageBox.critical(self, "Share Error", f"Failed to share '{os.path.basename(file_path)}':\n{e}")
        self.save_mobile_history()
        self.update_folder_info()
        if skipped:
            QMessageBox.warning(self, "Files Skipped", f"Added {count} file(s); skipped {len(skipped)} duplicate(s).")
        elif count > 0:
            QMessageBox.information(self, "Success", f"Added {count} file(s) to Mobile Share.")

    def update_folder_info(self):
        if not self.save_dir or not os.path.exists(self.save_dir):
            if hasattr(self, "folder_path_label"):
                self.folder_path_label.setText("No folder set")
                self.folder_stats_label.setText("0 files, 0.00 MB")
            return
        if hasattr(self, "folder_path_label"):
            self.folder_path_label.setText(self.save_dir)
            try:
                files = [f for f in os.listdir(self.save_dir) if os.path.isfile(os.path.join(self.save_dir, f))]
                total_size = sum(os.path.getsize(os.path.join(self.save_dir, f)) for f in files)
                self.folder_stats_label.setText(f"{len(files)} files, {total_size / (1024 * 1024):.2f} MB")
            except Exception:
                self.folder_stats_label.setText("Error reading folder")

    def load_mobile_history(self):
        try:
            if os.path.exists("mobile_history.json"):
                with open("mobile_history.json", "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.mobile_history_table.setRowCount(0)
                for entry in data:
                    row = self.mobile_history_table.rowCount()
                    self.mobile_history_table.insertRow(row)
                    type_str = entry.get("type", "")
                    type_item = QTableWidgetItem(type_str)
                    if type_str in ("Sent to Mobile", "mobile_sent"):
                        type_item.setText(self.lang_manager.get("mobile_sent"))
                        type_item.setData(Qt.ItemDataRole.UserRole, "mobile_sent")
                    elif type_str in ("Mobile Upload", "mobile_upload") or "Upload" in type_str:
                        type_item.setText(self.lang_manager.get("mobile_upload"))
                        type_item.setData(Qt.ItemDataRole.UserRole, "mobile_upload")
                    elif type_str in ("Mobile Download", "mobile_download") or "Download" in type_str:
                        type_item.setText(self.lang_manager.get("mobile_download"))
                        type_item.setData(Qt.ItemDataRole.UserRole, "mobile_download")
                    self.mobile_history_table.setItem(row, 0, type_item)
                    filename_item = QTableWidgetItem(entry.get("file", ""))
                    if entry.get("path"):
                        filename_item.setData(Qt.ItemDataRole.UserRole, entry["path"])
                    self.mobile_history_table.setItem(row, 1, filename_item)
                    self.mobile_history_table.setItem(row, 2, QTableWidgetItem(entry.get("size", "")))
                    self.mobile_history_table.setItem(row, 3, QTableWidgetItem(entry.get("time", "")))
        except Exception as e:
            logging.error(f"Failed to load mobile history: {e}")

    def save_mobile_history(self):
        data = []
        try:
            for i in range(self.mobile_history_table.rowCount()):
                type_item = self.mobile_history_table.item(i, 0)
                type_val = type_item.data(Qt.ItemDataRole.UserRole) or type_item.text()
                file_item = self.mobile_history_table.item(i, 1)
                data.append({
                    "type": type_val,
                    "file": file_item.text(),
                    "path": file_item.data(Qt.ItemDataRole.UserRole) or "",
                    "size": self.mobile_history_table.item(i, 2).text(),
                    "time": self.mobile_history_table.item(i, 3).text(),
                })
            with open("mobile_history.json", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception as e:
            logging.error(f"Failed to save mobile history: {e}")

    def clear_mobile_history(self):
        self.mobile_history_table.setRowCount(0)
        self.save_mobile_history()

    # ---------- Tray & Shutdown ----------
    @pyqtSlot(QSystemTrayIcon.ActivationReason)
    def on_tray_icon_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick:
            self.showNormal()
            self.activateWindow()

    def show_notification(self, title, message):
        if self.tray_icon.isVisible():
            self.tray_icon.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 3000)

    def quit_app(self):
        self._is_quitting = True
        self.close()

    def closeEvent(self, event):
        if not self._is_quitting:
            event.ignore()
            self.hide()
            self.show_notification("LANShare", "LANShare is running in the system tray.")
            return

        self.settings_manager.set("window_width", self.width())
        self.settings_manager.set("window_height", self.height())
        self.settings_manager.set("window_x", self.x())
        self.settings_manager.set("window_y", self.y())
        self.settings_manager.set("auto_accept", self.auto_accept_checkbox.isChecked())
        self.settings_manager.set("auto_refresh", self.auto_refresh_checkbox.isChecked())

        if self.sender_app:
            self.sender_app.stop()
        if self.receiver_app:
            self.receiver_app.stop()
        if hasattr(self, "web_thread") and self.web_thread and self.web_thread.isRunning():
            self.web_thread.stop()
            self.web_thread.wait(2000)
        if self.md5_worker and self.md5_worker.isRunning():
            self.md5_worker.cancel()
            self.md5_worker.wait(500)
        if self.discovery_worker and self.discovery_worker.isRunning():
            self.discovery_worker.wait(500)

        self.tray_icon.hide()
        event.accept()
        QApplication.quit()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
