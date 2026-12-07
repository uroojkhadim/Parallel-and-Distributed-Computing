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
    QGridLayout,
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
    QScrollArea,
    QStackedWidget,
    QStyle,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from core import (
    P2PApp,
    compute_md5,
    get_active_ipv4_interfaces,
    get_local_ip,
    get_resource_path,
)
from history_manager import HistoryManager
from localization import LanguageManager
from recipient_dialog import RecipientSelectionDialog
from settings_manager import SettingsManager
from theme import DARK_STYLESHEET, LIGHT_STYLESHEET, apply_card_shadow
from web_server import MAX_CONNECTIONS, WebServerThread

log_path = os.path.join(tempfile.gettempdir(), "lanshare_app.log")
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s", filename=log_path)


class TimedMessageBox(QMessageBox):
    """QMessageBox with automatic timeout."""

    def __init__(self, timeout_ms=15000, parent=None):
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
                self.md5_calculated.emit(fp, compute_md5(fp))
            except Exception as e:
                logging.error(f"MD5 Error for {fp}: {e}")
                self.md5_calculated.emit(fp, "Error")


class DiscoveryWorker(QThread):
    """Asynchronous Wi-Fi / LAN peer discovery worker."""

    peers_found = pyqtSignal(list, bool)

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

        self.setWindowTitle("LANShare — Wi-Fi & LAN File Sharing")
        icon_path = get_resource_path("app.ico")
        if os.path.exists(icon_path):
            self.setWindowIcon(QIcon(icon_path))

        w = self.settings_manager.get("window_width", 1120)
        h = self.settings_manager.get("window_height", 740)
        x = self.settings_manager.get("window_x", 80)
        y = self.settings_manager.get("window_y", 80)
        self.resize(w, h)
        self.move(x, y)
        self.setMinimumSize(980, 680)
        self.setAcceptDrops(True)

        self.sender_app = None
        self.receiver_app = None
        self.md5_worker = None
        self.discovery_worker = None
        self.filenames = []
        self.discovered_peers = []
        self.chat_messages = {}  # peer_key -> list of (is_me, sender, text, timestamp)
        self.active_chat_peer = None
        self.web_active = False
        self._pending_auto_send = False
        self._is_transferring = False
        self._is_quitting = False
        self._pending_conn_socket = None
        self._pending_perm_socket = None

        self.current_theme = self.settings_manager.get("theme", "light")

        # Root Layout: Sidebar + Content Stack
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        root_layout = QHBoxLayout(central_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self._build_sidebar(root_layout)

        self.pages = QStackedWidget()
        root_layout.addWidget(self.pages, 1)

        self._build_dashboard_page()  # 0
        self._build_sender_page()     # 1
        self._build_receiver_page()   # 2
        self._build_chat_page()       # 3
        self._build_history_page()    # 4
        self._build_mobile_page()     # 5
        self._build_settings_page()   # 6

        self._setup_tray(icon_path)
        self.apply_theme()
        self.lang_manager.set_language(self.settings_manager.get("language", "en"))
        self.update_ui_text()
        self.switch_page(0)
        self.refresh_dashboard()

        # Background timers
        self.net_timer = QTimer(self)
        self.net_timer.timeout.connect(self.refresh_dashboard)
        self.net_timer.start(4000)

        self.discovery_timer = QTimer(self)
        self.discovery_timer.timeout.connect(self._auto_refresh_peers)
        self.discovery_timer.start(4500)

        # Auto-start receiver & initial scan
        QTimer.singleShot(250, lambda: self.start_receive_clicked(silent=True))
        QTimer.singleShot(500, lambda: self.search_receivers(is_manual=False))

    # ---------- Sidebar ----------
    def _build_sidebar(self, root_layout):
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(220)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 18, 14, 14)
        sb_layout.setSpacing(6)

        logo = QLabel("⚡ LANShare")
        logo.setObjectName("appLogo")
        tagline = QLabel("Wi-Fi & Direct LAN Transfer")
        tagline.setObjectName("appTagline")
        sb_layout.addWidget(logo)
        sb_layout.addWidget(tagline)
        sb_layout.addSpacing(14)

        self.nav_buttons = []
        nav_items = [
            ("🏠  Dashboard", 0),
            ("📤  Sender", 1),
            ("📥  Receiver", 2),
            ("💬  Chat", 3),
            ("🕘  Transfer History", 4),
            ("📱  Mobile Share", 5),
            ("⚙️  Settings", 6),
        ]
        for text, idx in nav_items:
            btn = QPushButton(text)
            btn.setObjectName("navBtn")
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda checked=False, i=idx: self.switch_page(i))
            sb_layout.addWidget(btn)
            self.nav_buttons.append(btn)

        sb_layout.addStretch()

        self.sidebar_status_card = QFrame()
        self.sidebar_status_card.setObjectName("card")
        sc_layout = QVBoxLayout(self.sidebar_status_card)
        sc_layout.setContentsMargins(10, 10, 10, 10)
        sc_layout.setSpacing(4)
        self.sb_ip_label = QLabel("IP: Detecting...")
        self.sb_ip_label.setObjectName("mutedLabel")
        self.sb_recv_label = QLabel("Receiver: Starting...")
        self.sb_recv_label.setObjectName("mutedLabel")
        sc_layout.addWidget(self.sb_ip_label)
        sc_layout.addWidget(self.sb_recv_label)
        sb_layout.addWidget(self.sidebar_status_card)

        root_layout.addWidget(sidebar)

    def switch_page(self, index):
        self.pages.setCurrentIndex(index)
        for i, btn in enumerate(self.nav_buttons):
            btn.setProperty("active", "true" if i == index else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if index == 0:
            self.refresh_dashboard()
        elif index == 3:
            self._refresh_chat_contacts()

    def _make_card(self):
        card = QFrame()
        card.setObjectName("card")
        apply_card_shadow(card)
        return card

    # ---------- Page 0: Dashboard ----------
    def _build_dashboard_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)

        title = QLabel("Dashboard")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Overview of your Wi-Fi / LAN connection, connected devices, and recent transfers.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # 4 Status Cards
        cards_row = QHBoxLayout()
        cards_row.setSpacing(14)

        def _stat_card(heading, initial_val):
            c = self._make_card()
            cl = QVBoxLayout(c)
            cl.setContentsMargins(16, 14, 16, 14)
            cl.setSpacing(6)
            h_lbl = QLabel(heading)
            h_lbl.setObjectName("mutedLabel")
            v_lbl = QLabel(initial_val)
            v_lbl.setObjectName("statValue")
            v_lbl.setWordWrap(True)
            cl.addWidget(h_lbl)
            cl.addWidget(v_lbl)
            return c, v_lbl

        c1, self.dash_wifi_val = _stat_card("Wi-Fi / LAN Status", "Checking...")
        c2, self.dash_ip_val = _stat_card("Local IP Address", get_local_ip())
        c3, self.dash_peers_val = _stat_card("Connected Devices", "0")
        c4, self.dash_recv_val = _stat_card("Receiver Status", "Active")
        for c in (c1, c2, c3, c4):
            cards_row.addWidget(c, 1)
        layout.addLayout(cards_row)

        # Quick Actions
        actions_card = self._make_card()
        ac_layout = QHBoxLayout(actions_card)
        ac_layout.setContentsMargins(16, 12, 16, 12)
        ac_label = QLabel("Quick Actions")
        ac_label.setObjectName("cardTitle")
        ac_layout.addWidget(ac_label)
        ac_layout.addStretch()

        btn_send = QPushButton("📤  Send Files / Folders")
        btn_send.setObjectName("primaryBtn")
        btn_send.clicked.connect(lambda: self.switch_page(1))
        btn_recv = QPushButton("📥  Open Receiver")
        btn_recv.clicked.connect(lambda: self.switch_page(2))
        btn_chat = QPushButton("💬  Open Chat")
        btn_chat.clicked.connect(lambda: self.switch_page(3))
        btn_scan = QPushButton("🔍  Scan Devices")
        btn_scan.clicked.connect(lambda: self.search_receivers(is_manual=True))
        for b in (btn_send, btn_recv, btn_chat, btn_scan):
            ac_layout.addWidget(b)
        layout.addWidget(actions_card)

        # Recent Transfers Card
        recent_card = self._make_card()
        rc_layout = QVBoxLayout(recent_card)
        rc_layout.setContentsMargins(16, 14, 16, 14)
        rc_layout.setSpacing(10)
        rc_head = QHBoxLayout()
        rc_title = QLabel("Recent File Transfers")
        rc_title.setObjectName("cardTitle")
        rc_view_all = QPushButton("View Full History →")
        rc_view_all.clicked.connect(lambda: self.switch_page(4))
        rc_head.addWidget(rc_title)
        rc_head.addStretch()
        rc_head.addWidget(rc_view_all)
        rc_layout.addLayout(rc_head)

        self.dash_recent_table = QTableWidget()
        self.dash_recent_table.setColumnCount(5)
        self.dash_recent_table.setHorizontalHeaderLabels(["Time", "Type", "File / Folder", "Size (MB)", "Status"])
        self.dash_recent_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.dash_recent_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        rc_layout.addWidget(self.dash_recent_table)
        layout.addWidget(recent_card, 1)

        self.pages.addWidget(page)

    def refresh_dashboard(self):
        ifaces = get_active_ipv4_interfaces()
        pc_name = platform.node() or "This PC"
        if ifaces:
            primary = ifaces[0]
            self.dash_wifi_val.setText(f"Connected ({primary['name']})")
            self.dash_ip_val.setText(", ".join(i["ip"] for i in ifaces[:2]))
            self.sb_ip_label.setText(f"IP: {primary['ip']}")
        else:
            self.dash_wifi_val.setText("Offline / No Adapter")
            self.dash_ip_val.setText("127.0.0.1")
            self.sb_ip_label.setText("IP: Offline")

        peer_count = len(self.discovered_peers)
        self.dash_peers_val.setText(f"{peer_count} Nearby")
        recv_active = self.receiver_app is not None
        self.dash_recv_val.setText("Active (Port 5000)" if recv_active else "Disabled")
        self.sb_recv_label.setText("Receiver: Active" if recv_active else "Receiver: Off")

        if hasattr(self, "recv_device_name_val"):
            self.recv_device_name_val.setText(pc_name)
            self.recv_local_ip_val.setText(self.dash_ip_val.text())

        # Populate recent transfers (top 6)
        self.dash_recent_table.setRowCount(0)
        for entry in self.history_manager.get_history()[:6]:
            r = self.dash_recent_table.rowCount()
            self.dash_recent_table.insertRow(r)
            self.dash_recent_table.setItem(r, 0, QTableWidgetItem(entry.get("timestamp", "")))
            self.dash_recent_table.setItem(r, 1, QTableWidgetItem(entry.get("direction", "")))
            self.dash_recent_table.setItem(r, 2, QTableWidgetItem(entry.get("filename", "")))
            self.dash_recent_table.setItem(r, 3, QTableWidgetItem(str(entry.get("size_mb", ""))))
            self.dash_recent_table.setItem(r, 4, QTableWidgetItem(entry.get("status", "")))

    # ---------- Page 1: Sender ----------
    def _build_sender_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Sender")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Select files or folders, pick a nearby device on Wi-Fi/LAN, and start transferring.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        body = QHBoxLayout()
        body.setSpacing(16)

        # Left Card: Files + Drag & Drop
        left_card = self._make_card()
        lc_layout = QVBoxLayout(left_card)
        lc_layout.setContentsMargins(16, 14, 16, 14)
        lc_layout.setSpacing(10)

        drop_zone = QFrame()
        drop_zone.setObjectName("dropZone")
        dz_layout = QVBoxLayout(drop_zone)
        dz_layout.setContentsMargins(16, 16, 16, 16)
        dz_layout.setSpacing(8)
        dz_title = QLabel("📁  Drag & drop files or folders here")
        dz_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        dz_title.setStyleSheet("font-weight: 600; font-size: 14px;")
        dz_btns = QHBoxLayout()
        dz_btns.addStretch()
        self.file_btn = QPushButton("Select Files")
        self.file_btn.setObjectName("primaryBtn")
        self.file_btn.clicked.connect(self.select_files)
        self.folder_btn = QPushButton("Select Folder")
        self.folder_btn.clicked.connect(self.select_folder)
        self.clear_file_btn = QPushButton("Clear")
        self.clear_file_btn.clicked.connect(self.clear_files)
        dz_btns.addWidget(self.file_btn)
        dz_btns.addWidget(self.folder_btn)
        dz_btns.addWidget(self.clear_file_btn)
        dz_btns.addStretch()
        dz_layout.addWidget(dz_title)
        dz_layout.addLayout(dz_btns)
        lc_layout.addWidget(drop_zone)

        self.file_table = QTableWidget()
        self.file_table.setColumnCount(4)
        self.file_table.setHorizontalHeaderLabels(["File / Folder", "Size (MB)", "MD5", "Status"])
        self.file_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.file_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.file_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.file_table.customContextMenuRequested.connect(self.show_sender_file_context_menu)
        lc_layout.addWidget(self.file_table, 1)

        self.compress_check = QCheckBox("Compress folders into ZIP before sending (auto-extracts on receiver)")
        lc_layout.addWidget(self.compress_check)
        body.addWidget(left_card, 3)

        # Right Card: Nearby Devices & Transfer Controls
        right_card = self._make_card()
        rc_layout = QVBoxLayout(right_card)
        rc_layout.setContentsMargins(16, 14, 16, 14)
        rc_layout.setSpacing(10)

        peer_hdr = QHBoxLayout()
        peer_title = QLabel("Nearby Devices")
        peer_title.setObjectName("cardTitle")
        self.search_btn = QPushButton("🔍 Scan")
        self.search_btn.clicked.connect(lambda: self.search_receivers(is_manual=True))
        peer_hdr.addWidget(peer_title)
        peer_hdr.addStretch()
        peer_hdr.addWidget(self.search_btn)
        rc_layout.addLayout(peer_hdr)

        self.discovery_status_lbl = QLabel("Auto-discovering devices on Wi-Fi / LAN...")
        self.discovery_status_lbl.setObjectName("mutedLabel")
        rc_layout.addWidget(self.discovery_status_lbl)

        self.receiver_list = QListWidget()
        self.receiver_list.itemSelectionChanged.connect(self.on_peer_selected)
        rc_layout.addWidget(self.receiver_list, 1)

        direct_row = QHBoxLayout()
        self.direct_ip_input = QLineEdit()
        self.direct_ip_input.setPlaceholderText("Direct IP (e.g. 192.168.1.15:5000)")
        self.direct_connect_btn = QPushButton("Connect IP")
        self.direct_connect_btn.clicked.connect(self.direct_connect_clicked)
        direct_row.addWidget(self.direct_ip_input)
        direct_row.addWidget(self.direct_connect_btn)
        rc_layout.addLayout(direct_row)

        conn_row = QHBoxLayout()
        self.connect_btn = QPushButton("Connect")
        self.connect_btn.clicked.connect(self.connect_to_receiver)
        self.connect_btn.setEnabled(False)
        self.disconnect_btn = QPushButton("Disconnect")
        self.disconnect_btn.clicked.connect(self.disconnect_sender)
        self.disconnect_btn.setEnabled(False)
        conn_row.addWidget(self.connect_btn)
        conn_row.addWidget(self.disconnect_btn)
        rc_layout.addLayout(conn_row)

        self.send_btn = QPushButton("📤  Send Files")
        self.send_btn.setObjectName("primaryBtn")
        self.send_btn.setMinimumHeight(38)
        self.send_btn.clicked.connect(self.send_files)
        self.send_btn.setEnabled(False)
        rc_layout.addWidget(self.send_btn)

        ctrl_row = QHBoxLayout()
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.clicked.connect(self.toggle_pause)
        self.pause_btn.setEnabled(False)
        self.stop_btn = QPushButton("Cancel Transfer")
        self.stop_btn.setObjectName("dangerBtn")
        self.stop_btn.clicked.connect(self.stop_sender_transfer)
        self.stop_btn.setEnabled(False)
        ctrl_row.addWidget(self.pause_btn)
        ctrl_row.addWidget(self.stop_btn)
        rc_layout.addLayout(ctrl_row)

        self.selected_peer_label = QLabel("Selected: none")
        self.selected_peer_label.setObjectName("mutedLabel")
        self.connection_status_label = QLabel("Status: Disconnected")
        self.connection_status_label.setObjectName("mutedLabel")
        self.connection_status_label.setWordWrap(True)
        rc_layout.addWidget(self.selected_peer_label)
        rc_layout.addWidget(self.connection_status_label)

        body.addWidget(right_card, 2)
        layout.addLayout(body, 1)

        # Bottom Progress Card
        prog_card = self._make_card()
        pc_layout = QHBoxLayout(prog_card)
        pc_layout.setContentsMargins(16, 12, 16, 12)
        self.progress = QProgressBar()
        self.progress_label = QLabel("0%")
        self.stats_label = QLabel("Speed: -  |  ETA: -")
        self.stats_label.setObjectName("mutedLabel")
        self.stats_label.setMinimumWidth(290)
        pc_layout.addWidget(self.progress, 2)
        pc_layout.addWidget(self.progress_label)
        pc_layout.addWidget(self.stats_label)
        layout.addWidget(prog_card)

        self.pages.addWidget(page)

    # ---------- Page 2: Receiver ----------
    def _build_receiver_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Receiver")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Manage incoming file requests, save location, and receiver availability.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Top Status & Controls Card
        top_card = self._make_card()
        tc_layout = QGridLayout(top_card)
        tc_layout.setContentsMargins(16, 14, 16, 14)
        tc_layout.setHorizontalSpacing(16)
        tc_layout.setVerticalSpacing(10)

        self.recv_status_badge = QLabel("● Active")
        self.recv_status_badge.setObjectName("badgeSuccess")
        self.recv_device_name_val = QLabel(platform.node() or "This PC")
        self.recv_local_ip_val = QLabel(get_local_ip())

        self.listen_port = QLineEdit(str(self.settings_manager.get("listen_port", 5000)))
        self.listen_port.setMaximumWidth(90)
        self.start_receive_btn = QPushButton("Enable Receiving")
        self.start_receive_btn.setObjectName("successBtn")
        self.start_receive_btn.clicked.connect(lambda: self.start_receive_clicked(silent=False))
        self.stop_receive_btn = QPushButton("Disable Receiving")
        self.stop_receive_btn.setObjectName("dangerBtn")
        self.stop_receive_btn.clicked.connect(self.stop_receiving)
        self.stop_receive_btn.setEnabled(False)

        tc_layout.addWidget(QLabel("Receiver Status:"), 0, 0)
        tc_layout.addWidget(self.recv_status_badge, 0, 1)
        tc_layout.addWidget(QLabel("Device Name:"), 0, 2)
        tc_layout.addWidget(self.recv_device_name_val, 0, 3)
        tc_layout.addWidget(QLabel("Local IP:"), 0, 4)
        tc_layout.addWidget(self.recv_local_ip_val, 0, 5)

        tc_layout.addWidget(QLabel("Port:"), 1, 0)
        tc_layout.addWidget(self.listen_port, 1, 1)
        tc_layout.addWidget(self.start_receive_btn, 1, 2, 1, 2)
        tc_layout.addWidget(self.stop_receive_btn, 1, 4, 1, 2)

        self.save_dir_btn = QPushButton("Choose Save Folder")
        self.save_dir_btn.clicked.connect(self.choose_save_folder)
        self.open_save_dir_btn = QPushButton("Open Folder")
        self.open_save_dir_btn.clicked.connect(lambda: self.open_file_in_os(self.save_dir))
        self.save_dir_display = QLabel(self.save_dir)
        self.save_dir_display.setObjectName("mutedLabel")
        self.auto_accept_checkbox = QCheckBox("Auto-accept incoming requests")
        self.auto_accept_checkbox.setChecked(self.settings_manager.get("auto_accept", True))

        tc_layout.addWidget(self.save_dir_btn, 2, 0, 1, 2)
        tc_layout.addWidget(self.open_save_dir_btn, 2, 2)
        tc_layout.addWidget(self.save_dir_display, 2, 3, 1, 2)
        tc_layout.addWidget(self.auto_accept_checkbox, 2, 5)
        layout.addWidget(top_card)

        # Incoming Request Banner (visible when manual approval is needed)
        self.incoming_req_card = self._make_card()
        irc_layout = QHBoxLayout(self.incoming_req_card)
        irc_layout.setContentsMargins(16, 12, 16, 12)
        self.incoming_req_label = QLabel("Incoming Request:")
        self.incoming_req_label.setStyleSheet("font-weight: 600;")
        self.btn_accept_req = QPushButton("✓ Accept")
        self.btn_accept_req.setObjectName("successBtn")
        self.btn_reject_req = QPushButton("✕ Reject")
        self.btn_reject_req.setObjectName("dangerBtn")
        irc_layout.addWidget(self.incoming_req_label, 1)
        irc_layout.addWidget(self.btn_accept_req)
        irc_layout.addWidget(self.btn_reject_req)
        self.incoming_req_card.hide()
        layout.addWidget(self.incoming_req_card)

        # Received Files History Card
        table_card = self._make_card()
        tb_layout = QVBoxLayout(table_card)
        tb_layout.setContentsMargins(16, 14, 16, 14)
        hdr = QLabel("Received Files")
        hdr.setObjectName("cardTitle")
        tb_layout.addWidget(hdr)

        self.received_files_table = QTableWidget()
        self.received_files_table.setColumnCount(4)
        self.received_files_table.setHorizontalHeaderLabels(["File / Folder", "Size (MB)", "Saved Path", "Status"])
        self.received_files_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.received_files_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.received_files_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.received_files_table.customContextMenuRequested.connect(self.show_receiver_file_context_menu)
        tb_layout.addWidget(self.received_files_table)
        layout.addWidget(table_card, 1)

        # Receiver Progress Card
        rprog_card = self._make_card()
        rp_layout = QHBoxLayout(rprog_card)
        rp_layout.setContentsMargins(16, 12, 16, 12)
        self.receiver_progress = QProgressBar()
        self.receiver_progress_label = QLabel("0%")
        self.receiver_stats_label = QLabel("Speed: -  |  ETA: -")
        self.receiver_stats_label.setObjectName("mutedLabel")
        self.pause_recv_btn = QPushButton("Pause")
        self.pause_recv_btn.clicked.connect(self.toggle_receiver_pause)
        self.pause_recv_btn.setEnabled(False)
        self.stop_recv_btn = QPushButton("Cancel")
        self.stop_recv_btn.setObjectName("dangerBtn")
        self.stop_recv_btn.clicked.connect(self.stop_receiver_transfer)
        self.stop_recv_btn.setEnabled(False)
        rp_layout.addWidget(self.receiver_progress, 2)
        rp_layout.addWidget(self.receiver_progress_label)
        rp_layout.addWidget(self.receiver_stats_label)
        rp_layout.addWidget(self.pause_recv_btn)
        rp_layout.addWidget(self.stop_recv_btn)
        layout.addWidget(rprog_card)

        self.receiver_info_label = QLabel("Listening for incoming transfers...")
        self.receiver_info_label.setObjectName("mutedLabel")
        layout.addWidget(self.receiver_info_label)

        self.pages.addWidget(page)

    # ---------- Page 3: Chat ----------
    def _build_chat_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Chat")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Real-time messaging and quick file attachments over your local Wi-Fi / LAN.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        chat_split = QHBoxLayout()
        chat_split.setSpacing(14)

        # Left Contacts Sidebar
        contacts_card = self._make_card()
        contacts_card.setFixedWidth(260)
        cc_layout = QVBoxLayout(contacts_card)
        cc_layout.setContentsMargins(12, 12, 12, 12)
        cc_layout.setSpacing(8)

        self.chat_search_input = QLineEdit()
        self.chat_search_input.setPlaceholderText("🔍 Search devices...")
        self.chat_search_input.textChanged.connect(self._refresh_chat_contacts)
        cc_layout.addWidget(self.chat_search_input)

        self.chat_contacts_list = QListWidget()
        self.chat_contacts_list.itemSelectionChanged.connect(self._on_chat_contact_selected)
        cc_layout.addWidget(self.chat_contacts_list, 1)

        self.chat_connect_btn = QPushButton("Connect to Chat")
        self.chat_connect_btn.setObjectName("primaryBtn")
        self.chat_connect_btn.clicked.connect(self._connect_selected_chat_peer)
        cc_layout.addWidget(self.chat_connect_btn)
        chat_split.addWidget(contacts_card)

        # Right Chat Conversation Card
        conv_card = self._make_card()
        cv_layout = QVBoxLayout(conv_card)
        cv_layout.setContentsMargins(16, 14, 16, 14)
        cv_layout.setSpacing(10)

        self.chat_peer_header = QLabel("No device selected")
        self.chat_peer_header.setObjectName("cardTitle")
        self.chat_peer_status = QLabel("● Offline — Select a nearby device and click Connect")
        self.chat_peer_status.setObjectName("mutedLabel")
        cv_layout.addWidget(self.chat_peer_header)
        cv_layout.addWidget(self.chat_peer_status)

        self.chat_scroll = QScrollArea()
        self.chat_scroll.setWidgetResizable(True)
        self.chat_container = QWidget()
        self.chat_messages_layout = QVBoxLayout(self.chat_container)
        self.chat_messages_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.chat_messages_layout.setSpacing(8)
        self.chat_scroll.setWidget(self.chat_container)
        cv_layout.addWidget(self.chat_scroll, 1)

        self.chat_empty_label = QLabel("No device connected.\nDiscover a device on Wi-Fi/LAN and connect to start real-time messaging.")
        self.chat_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.chat_empty_label.setObjectName("mutedLabel")
        self.chat_messages_layout.addWidget(self.chat_empty_label)

        input_row = QHBoxLayout()
        self.chat_attach_btn = QPushButton("📎")
        self.chat_attach_btn.setToolTip("Attach & Send File")
        self.chat_attach_btn.setFixedWidth(42)
        self.chat_attach_btn.clicked.connect(self._chat_attach_file)
        self.chat_input = QLineEdit()
        self.chat_input.setPlaceholderText("Type a message and press Enter...")
        self.chat_input.returnPressed.connect(self._send_chat_message_ui)
        self.chat_send_btn = QPushButton("Send")
        self.chat_send_btn.setObjectName("primaryBtn")
        self.chat_send_btn.clicked.connect(self._send_chat_message_ui)
        input_row.addWidget(self.chat_attach_btn)
        input_row.addWidget(self.chat_input, 1)
        input_row.addWidget(self.chat_send_btn)
        cv_layout.addLayout(input_row)

        chat_split.addWidget(conv_card, 1)
        layout.addLayout(chat_split, 1)
        self.pages.addWidget(page)

    def _refresh_chat_contacts(self):
        query = self.chat_search_input.text().strip().lower() if hasattr(self, "chat_search_input") else ""
        self.chat_contacts_list.clear()
        connected_ip = self.sender_app.target_host if (self.sender_app and self.sender_app.connected) else None
        for peer in self.discovered_peers:
            ip, port, hostname = peer["ip"], peer["port"], peer["hostname"]
            if query and query not in hostname.lower() and query not in ip:
                continue
            is_online = (connected_ip == ip)
            dot = "🟢" if is_online else "⚪"
            item = QListWidgetItem(f"{dot}  {hostname}\n      {ip}:{port} [{peer.get('link', 'LAN')}]")
            item.setData(Qt.ItemDataRole.UserRole, (ip, port, hostname))
            self.chat_contacts_list.addItem(item)

    def _on_chat_contact_selected(self):
        sel = self.chat_contacts_list.selectedItems()
        if not sel:
            return
        ip, port, hostname = sel[0].data(Qt.ItemDataRole.UserRole)
        self.active_chat_peer = f"{ip}:{port}"
        self.chat_peer_header.setText(f"{hostname} ({ip}:{port})")
        is_conn = bool(self.sender_app and self.sender_app.connected and self.sender_app.target_host == ip)
        if is_conn:
            self.chat_peer_status.setText("🟢 Online — Connected via TCP")
        else:
            self.chat_peer_status.setText("⚪ Offline — Click 'Connect to Chat' to open connection")
        self._render_chat_history()

    def _connect_selected_chat_peer(self):
        sel = self.chat_contacts_list.selectedItems()
        if not sel:
            QMessageBox.information(self, "Chat", "Select a device from the Contacts list first.")
            return
        ip, port, hostname = sel[0].data(Qt.ItemDataRole.UserRole)
        self._start_connect(ip, port, hostname)

    def _send_chat_message_ui(self):
        text = self.chat_input.text().strip()
        if not text:
            return
        if not (self.sender_app and self.sender_app.connected) and not (self.receiver_app and self.receiver_app.active_socket):
            QMessageBox.warning(self, "Not Connected", "Connect to a device first to send messages.")
            return
        target_app = self.sender_app if (self.sender_app and self.sender_app.connected) else self.receiver_app
        target_app.send_chat_message(text)
        peer_key = self.active_chat_peer or (f"{target_app.target_host}:{target_app.target_port}" if target_app.target_host else "Peer")
        self._append_chat_bubble(peer_key, True, "You", text)
        self.chat_input.clear()

    def _chat_attach_file(self):
        if not (self.sender_app and self.sender_app.connected):
            QMessageBox.warning(self, "Not Connected", "Connect to a device first to attach and send a file.")
            return
        files, _ = QFileDialog.getOpenFileNames(self, "Select File to Send in Chat")
        if not files:
            return
        peer_key = self.active_chat_peer or f"{self.sender_app.target_host}:{self.sender_app.target_port}"
        for f in files:
            self._append_chat_bubble(peer_key, True, "You", f"📎 Sending file: {os.path.basename(f)}")
        self.add_files(files)
        threading.Thread(target=self.sender_app.send_files, args=(None, None, files, None, True), daemon=True).start()

    @pyqtSlot(str, str)
    def on_chat_received(self, sender, message):
        peer_key = self.active_chat_peer or sender
        self._append_chat_bubble(peer_key, False, sender, message)
        if self.pages.currentIndex() != 3:
            self.show_notification(f"Message from {sender}", message)

    def _append_chat_bubble(self, peer_key, is_me, sender, text):
        ts = time.strftime("%H:%M")
        self.chat_messages.setdefault(peer_key, []).append((is_me, sender, text, ts))
        self.active_chat_peer = peer_key
        self._render_chat_history()

    def _render_chat_history(self):
        while self.chat_messages_layout.count():
            item = self.chat_messages_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        msgs = self.chat_messages.get(self.active_chat_peer, [])
        if not msgs:
            lbl = QLabel("No messages yet. Send a message or attach a file below.")
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setObjectName("mutedLabel")
            self.chat_messages_layout.addWidget(lbl)
            return

        for is_me, sender, text, ts in msgs:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(0, 2, 0, 2)
            bubble = QFrame()
            bl = QVBoxLayout(bubble)
            bl.setContentsMargins(12, 8, 12, 8)
            bl.setSpacing(2)
            msg_lbl = QLabel(text)
            msg_lbl.setWordWrap(True)
            time_lbl = QLabel(f"{sender} • {ts}")
            time_lbl.setStyleSheet("font-size: 10px; opacity: 0.75;")
            if is_me:
                bubble.setStyleSheet("background-color: #2563EB; color: #FFFFFF; border-radius: 12px;")
                msg_lbl.setStyleSheet("color: #FFFFFF; background: transparent;")
                time_lbl.setStyleSheet("color: #DBEAFE; font-size: 10px; background: transparent;")
                rl.addStretch()
                rl.addWidget(bubble)
            else:
                bg = "#E2E8F0" if self.current_theme == "light" else "#334155"
                fg = "#0F172A" if self.current_theme == "light" else "#F8FAFC"
                bubble.setStyleSheet(f"background-color: {bg}; color: {fg}; border-radius: 12px;")
                msg_lbl.setStyleSheet(f"color: {fg}; background: transparent;")
                time_lbl.setStyleSheet("color: #64748B; font-size: 10px; background: transparent;")
                rl.addWidget(bubble)
                rl.addStretch()
            bl.addWidget(msg_lbl)
            bl.addWidget(time_lbl)
            self.chat_messages_layout.addWidget(row)

        QTimer.singleShot(50, lambda: self.chat_scroll.verticalScrollBar().setValue(self.chat_scroll.verticalScrollBar().maximum()))

    # ---------- Page 4: History ----------
    def _build_history_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Transfer History")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Complete log of all sent and received files, folders, and data.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        card = self._make_card()
        cl = QVBoxLayout(card)
        cl.setContentsMargins(16, 14, 16, 14)

        self.history_table = QTableWidget()
        self.history_table.setColumnCount(7)
        self.history_table.setHorizontalHeaderLabels(["Time", "Type", "File / Folder", "Size (MB)", "Peer", "Speed", "Status"])
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.history_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.history_table.customContextMenuRequested.connect(self.show_history_context_menu)
        cl.addWidget(self.history_table)

        btns = QHBoxLayout()
        self.export_history_btn = QPushButton("Export CSV")
        self.export_history_btn.clicked.connect(self.export_history_csv)
        self.clear_history_btn = QPushButton("Clear History")
        self.clear_history_btn.clicked.connect(self.clear_history)
        btns.addWidget(self.export_history_btn)
        btns.addStretch()
        btns.addWidget(self.clear_history_btn)
        cl.addLayout(btns)

        layout.addWidget(card, 1)
        self.populate_history_table()
        self.pages.addWidget(page)

    # ---------- Page 5: Mobile Share ----------
    def _build_mobile_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Mobile Share")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Share files with phones on the same Wi-Fi network via browser.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        card = self._make_card()
        ml = QVBoxLayout(card)
        ml.setContentsMargins(16, 14, 16, 14)
        ml.setSpacing(10)

        self.web_status_label = QLabel("Mobile Server: Stopped")
        self.web_status_label.setObjectName("cardTitle")
        self.web_url_label = QLabel("URL: -")
        self.web_url_label.setObjectName("mutedLabel")
        self.otp_display = QLabel("Code: -")
        self.otp_display.setStyleSheet("font-size: 20px; font-weight: 700; color: #16A34A; font-family: monospace;")
        ml.addWidget(self.web_status_label)
        ml.addWidget(self.web_url_label)
        ml.addWidget(self.otp_display)

        ctrl = QHBoxLayout()
        self.start_web_btn = QPushButton("Start Mobile Server")
        self.start_web_btn.setObjectName("primaryBtn")
        self.start_web_btn.clicked.connect(self.start_web_server)
        self.stop_web_btn = QPushButton("Stop Server")
        self.stop_web_btn.clicked.connect(self.stop_web_server)
        self.stop_web_btn.setEnabled(False)
        self.reset_code_btn = QPushButton("Reset Code")
        self.reset_code_btn.clicked.connect(self.reset_otp_code)
        self.reset_code_btn.setEnabled(False)
        self.share_files_btn = QPushButton("Share Files to Mobile...")
        self.share_files_btn.clicked.connect(self.share_files_to_mobile)
        for b in (self.start_web_btn, self.stop_web_btn, self.reset_code_btn, self.share_files_btn):
            ctrl.addWidget(b)
        ml.addLayout(ctrl)

        self.devices_count_label = QLabel(f"Authorized Devices: 0/{MAX_CONNECTIONS}")
        self.devices_list = QListWidget()
        self.devices_list.setMaximumHeight(90)
        ml.addWidget(self.devices_count_label)
        ml.addWidget(self.devices_list)

        self.mobile_history_table = QTableWidget()
        self.mobile_history_table.setColumnCount(4)
        self.mobile_history_table.setHorizontalHeaderLabels(["Type", "File", "Size", "Time"])
        self.mobile_history_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        ml.addWidget(self.mobile_history_table, 1)

        self.load_mobile_history()
        layout.addWidget(card, 1)
        self.pages.addWidget(page)

    # ---------- Page 6: Settings ----------
    def _build_settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel("Settings")
        title.setObjectName("pageTitle")
        subtitle = QLabel("Customize appearance, language, discovery, and transfer behavior.")
        subtitle.setObjectName("pageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        card = self._make_card()
        sl = QGridLayout(card)
        sl.setContentsMargins(18, 18, 18, 18)
        sl.setVerticalSpacing(14)
        sl.setHorizontalSpacing(20)

        sl.addWidget(QLabel("Theme:"), 0, 0)
        self.theme_btn = QPushButton("Switch to Dark Mode")
        self.theme_btn.clicked.connect(self.toggle_theme)
        sl.addWidget(self.theme_btn, 0, 1)

        sl.addWidget(QLabel("Language:"), 1, 0)
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("English", "en")
        self.lang_combo.addItem("Русский", "ru")
        self.lang_combo.addItem("Қазақша", "kk")
        idx = self.lang_combo.findData(self.settings_manager.get("language", "en"))
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        self.lang_combo.currentIndexChanged.connect(self.change_language)
        sl.addWidget(self.lang_combo, 1, 1)

        self.auto_refresh_checkbox = QCheckBox("Auto-discover nearby devices on Wi-Fi / LAN")
        self.auto_refresh_checkbox.setChecked(self.settings_manager.get("auto_refresh", True))
        sl.addWidget(self.auto_refresh_checkbox, 2, 0, 1, 2)

        reset_btn = QPushButton("↻  Reset Application State")
        reset_btn.clicked.connect(self.on_app_refresh)
        sl.addWidget(reset_btn, 3, 0)

        layout.addWidget(card)
        layout.addStretch()
        self.pages.addWidget(page)

    # ---------- Theme & Localization ----------
    def change_language(self, index):
        lang_code = self.lang_combo.currentData()
        self.lang_manager.set_language(lang_code)
        self.settings_manager.set("language", lang_code)
        self.update_ui_text()

    def toggle_theme(self):
        self.current_theme = "dark" if self.current_theme == "light" else "light"
        self.settings_manager.set("theme", self.current_theme)
        self.apply_theme()
        self.update_ui_text()
        self._render_chat_history()

    def apply_theme(self):
        if self.current_theme == "dark":
            self.setStyleSheet(DARK_STYLESHEET)
            self._set_title_bar_color(dark=True)
        else:
            self.setStyleSheet(LIGHT_STYLESHEET)
            self._set_title_bar_color(dark=False)

    def _set_title_bar_color(self, dark=False):
        try:
            hwnd = int(self.winId())
            windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, byref(c_int(1 if dark else 0)), 4)
        except Exception:
            pass

    def update_ui_text(self):
        self.theme_btn.setText("Switch to Light Mode" if self.current_theme == "dark" else "Switch to Dark Mode")

    def on_app_refresh(self):
        self.disconnect_sender()
        self.clear_files()
        self.receiver_list.clear()
        self.discovered_peers = []
        self.selected_peer_label.setText("Selected: none")
        self.connection_status_label.setText("Status: Disconnected")
        self.progress.setValue(0)
        self.progress_label.setText("0%")
        self.stats_label.setText("Speed: -  |  ETA: -")
        self.search_receivers(is_manual=False)
        QMessageBox.information(self, "App Refreshed", "Application state has been reset.")

    # ---------- File & Folder Selection ----------
    def select_files(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Files")
        if files:
            self.add_files(files)

    def select_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Folder")
        if folder:
            self.add_files([folder])

    def get_dir_stats(self, start_path):
        total_size, count = 0, 0
        for dirpath, _, filenames in os.walk(start_path):
            for f in filenames:
                fp = os.path.join(dirpath, f)
                if not os.path.islink(fp):
                    total_size += os.path.getsize(fp)
                    count += 1
        return total_size, count

    def add_files(self, new_files):
        existing = set(self.filenames)
        for f in new_files:
            if f not in existing and os.path.exists(f):
                self.filenames.append(f)
                existing.add(f)

        self.file_table.setRowCount(0)
        for filepath in self.filenames:
            base_name = os.path.basename(os.path.abspath(filepath))
            r = self.file_table.rowCount()
            self.file_table.insertRow(r)
            if os.path.isdir(filepath):
                tb, cnt = self.get_dir_stats(filepath)
                size_mb = tb / (1024 * 1024)
                disp = f"📁 {base_name} ({cnt} files)"
            else:
                size_mb = os.path.getsize(filepath) / (1024 * 1024)
                disp = base_name
            item = QTableWidgetItem(disp)
            item.setData(Qt.ItemDataRole.UserRole, filepath)
            item.setData(Qt.ItemDataRole.UserRole + 1, base_name)
            self.file_table.setItem(r, 0, item)
            self.file_table.setItem(r, 1, QTableWidgetItem(f"{size_mb:.2f}"))
            self.file_table.setItem(r, 2, QTableWidgetItem("Folder" if os.path.isdir(filepath) else "..."))
            self.file_table.setItem(r, 3, QTableWidgetItem("Pending"))

        if self.md5_worker and self.md5_worker.isRunning():
            self.md5_worker.cancel()
            self.md5_worker.wait(400)
        self.md5_worker = MD5Worker(self.filenames)
        self.md5_worker.md5_calculated.connect(self.on_md5_calculated)
        self.md5_worker.start()

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.accept()
        else:
            event.ignore()

    def dropEvent(self, event):
        files = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if files:
            self.switch_page(1)
            self.add_files(files)

    def clear_files(self):
        self.filenames = []
        self.file_table.setRowCount(0)

    def on_md5_calculated(self, filepath, md5_hash):
        for r in range(self.file_table.rowCount()):
            item = self.file_table.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == filepath:
                self.file_table.setItem(r, 2, QTableWidgetItem(md5_hash[:10] if md5_hash not in ("Folder", "Error") else md5_hash))
                break

    # ---------- Discovery ----------
    def search_receivers(self, is_manual=True):
        if self.discovery_worker and self.discovery_worker.isRunning():
            return
        if is_manual:
            self.search_btn.setText("Scanning...")
            self.search_btn.setEnabled(False)
            self.discovery_status_lbl.setText("Scanning Wi-Fi / LAN for nearby devices...")
        self.discovery_worker = DiscoveryWorker(timeout=2.0, is_manual=is_manual)
        self.discovery_worker.peers_found.connect(self._on_peers_found)
        self.discovery_worker.start()

    def _on_peers_found(self, peers, is_manual):
        self.search_btn.setText("🔍 Scan")
        self.search_btn.setEnabled(True)
        self.discovered_peers = peers
        self._populate_peers(peers, is_manual=is_manual)
        self._refresh_chat_contacts()
        self.refresh_dashboard()

    def _populate_peers(self, peers, is_manual=False):
        sel_key = None
        sel = self.receiver_list.selectedItems()
        if sel and sel[0].data(Qt.ItemDataRole.UserRole):
            d = sel[0].data(Qt.ItemDataRole.UserRole)
            sel_key = (d[0], d[1])

        self.receiver_list.clear()
        for peer in peers:
            ip, port, hostname = peer["ip"], peer["port"], peer["hostname"]
            link = peer.get("link", "LAN")
            label = f"{hostname}  ({ip}:{port})  [{link}]"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, (ip, port, hostname))
            self.receiver_list.addItem(item)

        if sel_key:
            for i in range(self.receiver_list.count()):
                d = self.receiver_list.item(i).data(Qt.ItemDataRole.UserRole)
                if d and (d[0], d[1]) == sel_key:
                    self.receiver_list.setCurrentRow(i)
                    break

        if self.receiver_list.count() > 0:
            self.discovery_status_lbl.setText(f"Found {self.receiver_list.count()} device(s) nearby.")
            if not self.receiver_list.selectedItems():
                self.receiver_list.setCurrentRow(0)
        else:
            self.discovery_status_lbl.setText("No devices found yet. Ensure receiver is open on the same Wi-Fi/LAN.")

    def _auto_refresh_peers(self):
        if not self.auto_refresh_checkbox.isChecked():
            return
        if self._is_transferring or (self.sender_app and self.sender_app.connected):
            return
        self.search_receivers(is_manual=False)

    def on_peer_selected(self):
        sel = self.receiver_list.selectedItems()
        if not sel:
            self.selected_peer_label.setText("Selected: none")
            if not (self.sender_app and self.sender_app.connected):
                self.connect_btn.setEnabled(False)
                self.send_btn.setEnabled(False)
            return
        ip, port, hostname = sel[0].data(Qt.ItemDataRole.UserRole)
        self.selected_peer_label.setText(f"Selected: {hostname} ({ip}:{port})")
        if not (self.sender_app and self.sender_app.connected):
            self.connect_btn.setEnabled(True)
            self.send_btn.setEnabled(True)

    # ---------- Connect & Send ----------
    def direct_connect_clicked(self):
        raw = self.direct_ip_input.text().strip()
        if not raw:
            QMessageBox.warning(self, "Direct IP", "Enter receiver IP (e.g. 192.168.1.15:5000).")
            return
        ip, port = (raw.rsplit(":", 1)[0], int(raw.rsplit(":", 1)[1])) if ":" in raw else (raw, 5000)
        self._start_connect(ip.strip(), port, ip.strip())

    def connect_to_receiver(self):
        sel = self.receiver_list.selectedItems()
        if not sel:
            QMessageBox.warning(self, "No Receiver", "Please select a receiver device first.")
            return
        ip, port, hostname = sel[0].data(Qt.ItemDataRole.UserRole)
        self._start_connect(ip, port, hostname)

    def _start_connect(self, ip, port, hostname=""):
        if self.sender_app and self.sender_app.connected:
            return
        self.sender_app = P2PApp("send", port=0, compress=self.compress_check.isChecked())
        self._connect_sender_signals(self.sender_app)
        sender_name = platform.node() or "Sender"
        self.connect_btn.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.connection_status_label.setText(f"Status: Connecting to {ip}:{port}...")

        def _worker():
            ok = self.sender_app.connect(ip, port, sender_name)
            self._connect_finished.emit(ok, f"{hostname or ip} ({ip}:{port})")

        threading.Thread(target=_worker, daemon=True).start()

    def _on_connect_finished(self, ok, target_desc):
        if ok:
            self.connect_btn.setEnabled(False)
            self.send_btn.setEnabled(True)
            self.disconnect_btn.setEnabled(True)
            self.selected_peer_label.setText(f"Selected: {target_desc}")
            self._refresh_chat_contacts()
            if self._pending_auto_send:
                self._pending_auto_send = False
                self.send_files()
        else:
            self._pending_auto_send = False
            self.connect_btn.setEnabled(bool(self.receiver_list.selectedItems()))
            self.send_btn.setEnabled(bool(self.receiver_list.selectedItems()))
            self.disconnect_btn.setEnabled(False)

    def send_files(self):
        if not self.filenames:
            QMessageBox.warning(self, "No Files", "Select files or folders to send first.")
            return
        if not self.sender_app or not self.sender_app.connected:
            sel = self.receiver_list.selectedItems()
            if not sel:
                QMessageBox.warning(self, "No Receiver", "Select a receiver device first.")
                return
            ip, port, hostname = sel[0].data(Qt.ItemDataRole.UserRole)
            reply = QMessageBox.question(
                self, "Confirm Target Device",
                f"Send {len(self.filenames)} item(s) to {hostname} ({ip}:{port})?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            self._pending_auto_send = True
            self._start_connect(ip, port, hostname)
            return

        pending = []
        for r in range(self.file_table.rowCount()):
            ni = self.file_table.item(r, 0)
            si = self.file_table.item(r, 3)
            if ni and si and si.text().lower() not in ("sent", "complete", "already present"):
                pending.append(ni.data(Qt.ItemDataRole.UserRole))
        if not pending:
            QMessageBox.information(self, "All Sent", "All selected items have already been sent.")
            return

        self.sender_app.compress = self.compress_check.isChecked()
        self._is_transferring = True
        self.stop_btn.setEnabled(True)
        self.pause_btn.setEnabled(True)
        self.send_btn.setEnabled(False)
        self.progress.setValue(0)
        self.progress_label.setText("0%")
        threading.Thread(target=self.sender_app.send_files, args=(None, None, pending, None, True), daemon=True).start()

    def disconnect_sender(self):
        self._pending_auto_send = False
        self._is_transferring = False
        if self.sender_app:
            self.sender_app.disconnect()
            self.sender_app = None
        self.send_btn.setEnabled(bool(self.receiver_list.selectedItems()))
        self.stop_btn.setEnabled(False)
        self.pause_btn.setEnabled(False)
        self.disconnect_btn.setEnabled(False)
        self.connect_btn.setEnabled(bool(self.receiver_list.selectedItems()))
        self.connection_status_label.setText("Status: Disconnected")
        self._refresh_chat_contacts()

    def toggle_pause(self):
        if self.sender_app:
            if not self.sender_app.paused:
                self.sender_app.pause_transfer()
                self.pause_btn.setText("Resume")
            else:
                self.sender_app.resume_transfer()
                self.pause_btn.setText("Pause")

    def stop_sender_transfer(self):
        self._is_transferring = False
        if self.sender_app:
            self.sender_app.stop_transfer()
        self.stop_btn.setEnabled(False)
        self.pause_btn.setEnabled(False)
        self.send_btn.setEnabled(True)

    # ---------- Receiver ----------
    def start_receive_clicked(self, silent=False):
        try:
            port = int(self.listen_port.text() or "5000")
            if self.receiver_app:
                return
            self.settings_manager.set("listen_port", port)
            self.receiver_app = P2PApp("receive", port=port, compress=True, save_dir=self.save_dir)
            self._connect_receiver_signals(self.receiver_app)
            threading.Thread(target=self.receiver_app.start, daemon=True).start()
            self.start_receive_btn.setEnabled(False)
            self.stop_receive_btn.setEnabled(True)
            self.recv_status_badge.setText("● Active")
            self.recv_status_badge.setObjectName("badgeSuccess")
            self.recv_status_badge.style().unpolish(self.recv_status_badge)
            self.recv_status_badge.style().polish(self.recv_status_badge)
            self.receiver_info_label.setText(f"Listening on {get_local_ip()}:{port}")
            self.refresh_dashboard()
        except Exception as e:
            if not silent:
                self.show_error(str(e))

    def stop_receiving(self):
        if self.receiver_app:
            self.receiver_app.stop()
            self.receiver_app = None
        self.start_receive_btn.setEnabled(True)
        self.stop_receive_btn.setEnabled(False)
        self.recv_status_badge.setText("● Disabled")
        self.recv_status_badge.setObjectName("badgeError")
        self.recv_status_badge.style().unpolish(self.recv_status_badge)
        self.recv_status_badge.style().polish(self.recv_status_badge)
        self.receiver_info_label.setText("Receiver disabled.")
        self.refresh_dashboard()

    def stop_receiver_transfer(self):
        if self.receiver_app:
            self.receiver_app.stop_transfer()
        self.stop_recv_btn.setEnabled(False)
        self.pause_recv_btn.setEnabled(False)

    def toggle_receiver_pause(self):
        if self.receiver_app:
            if not self.receiver_app.paused:
                self.receiver_app.pause_transfer()
                self.pause_recv_btn.setText("Resume")
            else:
                self.receiver_app.resume_transfer()
                self.pause_recv_btn.setText("Pause")

    def on_incoming_connection(self, sender_name, addr):
        self.receiver_info_label.setText(f"Incoming connection from {addr[0]}...")

    def on_connection_request(self, sender_name, p2p_app):
        client_socket = p2p_app._pending_client
        if self.auto_accept_checkbox.isChecked():
            client_socket.sendall(b"P2P_ACCEPT")
            p2p_app.transfer_ready.emit(client_socket)
            return
        self.showNormal()
        self.activateWindow()
        msg_box = TimedMessageBox(timeout_ms=15000, parent=self)
        msg_box.setWindowTitle("Incoming Connection")
        msg_box.setText(f"{sender_name} wants to connect. Allow?")
        msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if msg_box.exec() == QMessageBox.StandardButton.Yes:
            client_socket.sendall(b"P2P_ACCEPT")
            p2p_app.transfer_ready.emit(client_socket)
        else:
            client_socket.sendall(b"P2P_DENY")
            client_socket.close()

    def on_transfer_ready(self, client_socket):
        if self.receiver_app:
            self.stop_recv_btn.setEnabled(True)
            self.pause_recv_btn.setEnabled(True)
            threading.Thread(target=self.receiver_app.start_transfer, args=(client_socket,), daemon=True).start()

    def on_transfer_permission_requested(self, num_files, client_socket):
        if self.auto_accept_checkbox.isChecked():
            if self.receiver_app:
                self.receiver_app.submit_permission_response(client_socket, True)
            return
        msg_box = TimedMessageBox(timeout_ms=20000, parent=self)
        msg_box.setWindowTitle("Incoming File Request")
        msg_box.setText(f"Sender wants to send {num_files} file(s). Accept?")
        msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        approved = msg_box.exec() == QMessageBox.StandardButton.Yes
        if self.receiver_app:
            self.receiver_app.submit_permission_response(client_socket, approved)

    # ---------- Signal Handlers ----------
    def _connect_sender_signals(self, app_instance):
        app_instance.progress_updated.connect(self.update_sender_progress)
        app_instance.file_status.connect(self.update_sender_file_status)
        app_instance.file_progress.connect(self.update_sender_file_progress)
        app_instance.error_occurred.connect(self.show_error)
        app_instance.connection_status.connect(self.on_connection_status)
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
        app_instance.transfer_stats_detail.connect(self.update_receiver_stats_detail)
        app_instance.transfer_summary.connect(self.on_receiver_transfer_summary)
        app_instance.connection_requested.connect(self.on_connection_request)
        app_instance.transfer_ready.connect(self.on_transfer_ready)
        app_instance.transfer_completed.connect(self.on_receiver_transfer_completed)
        app_instance.transfer_permission_requested.connect(self.on_transfer_permission_requested)
        app_instance.file_metadata.connect(self.update_receiver_file_metadata)
        app_instance.chat_received.connect(self.on_chat_received)

    def on_connection_status(self, msg):
        if msg:
            self.connection_status_label.setText(f"Status: {msg}")

    def update_sender_progress(self, value):
        self.progress.setValue(value)
        self.progress_label.setText(f"{value}%")

    def update_sender_stats_detail(self, detail):
        done_mb = detail["transferred_bytes"] / (1024 * 1024)
        total_mb = detail["total_bytes"] / (1024 * 1024)
        self.stats_label.setText(f"{detail['speed_str']} | ETA: {detail['eta_str']} | {done_mb:.1f}/{total_mb:.1f} MB")

    def on_sender_transfer_summary(self, summary):
        self._last_send_speed = summary.get("avg_speed_str", "-")
        total_mb = summary["total_bytes"] / (1024 * 1024)
        self.stats_label.setText(f"Done: {summary['files']} file(s) ({total_mb:.2f} MB) • Avg {self._last_send_speed}")

    def on_sender_transfer_completed(self):
        self._is_transferring = False
        self.send_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.pause_btn.setEnabled(False)
        self.show_notification("Transfer Complete", "All selected files were sent successfully!")
        QMessageBox.information(self, "Transfer Complete", "All selected files/folders were sent successfully!")
        self.refresh_dashboard()

    def update_receiver_progress(self, value):
        self.receiver_progress.setValue(value)
        self.receiver_progress_label.setText(f"{value}%")

    def update_receiver_stats_detail(self, detail):
        done_mb = detail["transferred_bytes"] / (1024 * 1024)
        total_mb = detail["total_bytes"] / (1024 * 1024)
        self.receiver_stats_label.setText(f"{detail['speed_str']} | ETA: {detail['eta_str']} | {done_mb:.1f}/{total_mb:.1f} MB")

    def on_receiver_transfer_summary(self, summary):
        self._last_recv_speed = summary.get("avg_speed_str", "-")
        total_mb = summary["total_bytes"] / (1024 * 1024)
        self.receiver_stats_label.setText(f"Saved: {summary['files']} file(s) ({total_mb:.2f} MB) • Avg {self._last_recv_speed}")

    def on_receiver_transfer_completed(self):
        self.stop_recv_btn.setEnabled(False)
        self.pause_recv_btn.setEnabled(False)
        self.show_notification("Files Received", f"Saved to {self.save_dir}")
        self.refresh_dashboard()

    def update_sender_file_progress(self, filename, percent):
        for r in range(self.file_table.rowCount()):
            item = self.file_table.item(r, 0)
            if item and (item.data(Qt.ItemDataRole.UserRole + 1) == filename or os.path.basename(filename) == item.data(Qt.ItemDataRole.UserRole + 1)):
                self.file_table.setItem(r, 3, QTableWidgetItem(f"{percent}%"))
                break

    def update_receiver_file_progress(self, filename, percent):
        for r in range(self.received_files_table.rowCount()):
            item = self.received_files_table.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == filename:
                self.received_files_table.setItem(r, 3, QTableWidgetItem(f"{percent}%"))
                break

    def update_sender_file_status(self, filename, status):
        for r in range(self.file_table.rowCount()):
            item = self.file_table.item(r, 0)
            if item and (item.data(Qt.ItemDataRole.UserRole + 1) == filename or os.path.basename(filename) == item.data(Qt.ItemDataRole.UserRole + 1)):
                sw = QTableWidgetItem(status)
                if status.lower() in ("sent", "complete", "already present"):
                    peer = self.selected_peer_label.text().replace("Selected: ", "")
                    self.log_history_entry("Send", item.data(Qt.ItemDataRole.UserRole + 1), self.file_table.item(r, 1).text(), peer, "Success", speed=getattr(self, "_last_send_speed", "-"), path=item.data(Qt.ItemDataRole.UserRole) or "")
                self.file_table.setItem(r, 3, sw)
                break

    def update_receiver_file_metadata(self, filename, size_bytes):
        self._add_to_received_files(filename)
        for r in range(self.received_files_table.rowCount()):
            item = self.received_files_table.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == filename:
                self.received_files_table.setItem(r, 1, QTableWidgetItem(f"{size_bytes / (1024 * 1024):.2f}"))
                break

    def update_receiver_file_status(self, filename, status):
        if status.lower() in ("receiving", "received", "extracted", "already present"):
            self._add_to_received_files(filename)
        for r in range(self.received_files_table.rowCount()):
            item = self.received_files_table.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == filename:
                self.received_files_table.setItem(r, 3, QTableWidgetItem(status))
                if status.lower() in ("received", "complete", "extracted", "already present"):
                    peer = self.receiver_app.peer_name if self.receiver_app and self.receiver_app.peer_name else "Sender"
                    self.log_history_entry("Receive", filename, self.received_files_table.item(r, 1).text(), peer, "Success", speed=getattr(self, "_last_recv_speed", "-"), path=self.received_files_table.item(r, 2).text())
                break

    def _add_to_received_files(self, filename):
        for r in range(self.received_files_table.rowCount()):
            item = self.received_files_table.item(r, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == filename:
                return
        r = self.received_files_table.rowCount()
        self.received_files_table.insertRow(r)
        fp = os.path.join(self.save_dir, filename.replace("/", os.sep))
        ni = QTableWidgetItem(filename)
        ni.setData(Qt.ItemDataRole.UserRole, filename)
        self.received_files_table.setItem(r, 0, ni)
        self.received_files_table.setItem(r, 1, QTableWidgetItem("0.00"))
        self.received_files_table.setItem(r, 2, QTableWidgetItem(fp))
        self.received_files_table.setItem(r, 3, QTableWidgetItem("Receiving"))

    def show_error(self, message):
        if message:
            self._is_transferring = False
            self.stop_btn.setEnabled(False)
            self.pause_btn.setEnabled(False)
            self.send_btn.setEnabled(bool(self.receiver_list.selectedItems()) or bool(self.sender_app and self.sender_app.connected))
            QMessageBox.warning(self, "LANShare Error", message)

    def choose_save_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Choose Save Folder")
        if d:
            self.save_dir = d
            self.settings_manager.set("save_dir", d)
            self.save_dir_display.setText(d)
            if self.receiver_app:
                self.receiver_app.set_save_dir(d)
            if hasattr(self, "web_thread") and self.web_thread and self.web_thread.isRunning():
                self.web_thread.update_directory(d)

    # ---------- Context Menus ----------
    def show_sender_file_context_menu(self, pos):
        self._show_file_context_menu(self.file_table, pos, is_sender=True)

    def show_receiver_file_context_menu(self, pos):
        self._show_file_context_menu(self.received_files_table, pos, is_sender=False)

    def show_history_context_menu(self, pos):
        self._show_file_context_menu(self.history_table, pos, is_history=True)

    def _show_file_context_menu(self, table, pos, is_sender=False, is_history=False):
        menu = QMenu()
        open_act = menu.addAction("Open")
        dir_act = menu.addAction("Open Containing Folder")
        rem_act = menu.addAction("Remove from List")
        act = menu.exec(table.viewport().mapToGlobal(pos))
        if not act:
            return
        rows = table.selectionModel().selectedRows()
        if not rows:
            return
        row = rows[0].row()
        fp = None
        if is_sender:
            fp = table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        elif is_history:
            fp = table.item(row, 2).data(Qt.ItemDataRole.UserRole)
        else:
            fp = table.item(row, 2).text()
        if act == open_act and fp and os.path.exists(fp):
            self.open_file_in_os(fp)
        elif act == dir_act:
            folder = fp if (fp and os.path.isdir(fp)) else (os.path.dirname(fp) if fp else self.save_dir)
            if folder and os.path.exists(folder):
                self.open_file_in_os(folder)
        elif act == rem_act:
            table.removeRow(row)
            if is_sender and fp in self.filenames:
                self.filenames.remove(fp)

    def open_file_in_os(self, filepath):
        try:
            if filepath and os.path.exists(filepath):
                os.startfile(os.path.normpath(filepath))
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Could not open: {e}")

    # ---------- History ----------
    def populate_history_table(self):
        self.history_table.setRowCount(0)
        for entry in self.history_manager.get_history():
            r = self.history_table.rowCount()
            self.history_table.insertRow(r)
            self.history_table.setItem(r, 0, QTableWidgetItem(entry.get("timestamp", "")))
            self.history_table.setItem(r, 1, QTableWidgetItem(entry.get("direction", "")))
            fi = QTableWidgetItem(entry.get("filename", ""))
            if entry.get("path"):
                fi.setData(Qt.ItemDataRole.UserRole, entry["path"])
            self.history_table.setItem(r, 2, fi)
            self.history_table.setItem(r, 3, QTableWidgetItem(str(entry.get("size_mb", ""))))
            self.history_table.setItem(r, 4, QTableWidgetItem(entry.get("peer", "")))
            self.history_table.setItem(r, 5, QTableWidgetItem(entry.get("speed", "-")))
            self.history_table.setItem(r, 6, QTableWidgetItem(entry.get("status", "")))

    def log_history_entry(self, direction, filename, size_mb, peer, status, speed="-", path=""):
        self.history_manager.add_entry(direction, filename, size_mb, peer, status, speed=speed, path=path)
        self.populate_history_table()

    def clear_history(self):
        self.history_manager.clear_history()
        self.populate_history_table()
        self.refresh_dashboard()

    def export_history_csv(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export History CSV", os.path.join(self.save_dir, "lanshare_history.csv"), "CSV Files (*.csv)")
        if path:
            self.history_manager.export_csv(path)
            QMessageBox.information(self, "Exported", f"History exported to:\n{path}")

    # ---------- Mobile Web Server ----------
    def start_web_server(self):
        self.web_thread = WebServerThread(self.save_dir, lang_code=self.settings_manager.get("language", "en"))
        self.web_thread.status_msg.connect(lambda m: (self.web_status_label.setText(m), self.web_url_label.setText(f"URL: {m.split(': ', 1)[1]}") if "http" in m else None))
        self.web_thread.error_occurred.connect(lambda e: QMessageBox.critical(self, "Web Server Error", e))
        self.web_thread.transfer_log.connect(self.on_web_transfer)
        self.web_thread.otp_generated.connect(lambda otp: self.otp_display.setText(f"Code: {otp}"))
        self.web_thread.device_connected.connect(lambda ip, name: (self.devices_list.addItem(f"{name} ({ip})"), self.devices_count_label.setText(f"Authorized Devices: {self.devices_list.count()}/{MAX_CONNECTIONS}")))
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
        self.otp_display.setText("Code: -")
        self.devices_list.clear()
        self.web_active = False
        self.web_status_label.setText("Mobile Server: Stopped")
        self.web_url_label.setText("URL: -")

    def reset_otp_code(self):
        if hasattr(self, "web_thread") and self.web_thread:
            code = self.web_thread.reset_otp()
            self.devices_list.clear()
            QMessageBox.information(self, "Code Reset", f"New Connection Code: {code}")

    def on_web_transfer(self, direction, filename, size_mb, peer):
        r = self.mobile_history_table.rowCount()
        self.mobile_history_table.insertRow(r)
        self.mobile_history_table.setItem(r, 0, QTableWidgetItem(direction))
        self.mobile_history_table.setItem(r, 1, QTableWidgetItem(filename))
        self.mobile_history_table.setItem(r, 2, QTableWidgetItem(f"{size_mb:.2f} MB"))
        self.mobile_history_table.setItem(r, 3, QTableWidgetItem(time.strftime("%H:%M:%S")))
        self.save_mobile_history()

    def share_files_to_mobile(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Select Files to Share")
        if not files:
            return
        for fp in files:
            dest = os.path.join(self.save_dir, os.path.basename(fp))
            if not os.path.exists(dest):
                shutil.copy2(fp, self.save_dir)

    def load_mobile_history(self):
        if os.path.exists("mobile_history.json"):
            try:
                with open("mobile_history.json", "r", encoding="utf-8") as f:
                    for e in json.load(f):
                        r = self.mobile_history_table.rowCount()
                        self.mobile_history_table.insertRow(r)
                        self.mobile_history_table.setItem(r, 0, QTableWidgetItem(e.get("type", "")))
                        self.mobile_history_table.setItem(r, 1, QTableWidgetItem(e.get("file", "")))
                        self.mobile_history_table.setItem(r, 2, QTableWidgetItem(e.get("size", "")))
                        self.mobile_history_table.setItem(r, 3, QTableWidgetItem(e.get("time", "")))
            except Exception:
                pass

    def save_mobile_history(self):
        data = []
        for i in range(self.mobile_history_table.rowCount()):
            data.append({
                "type": self.mobile_history_table.item(i, 0).text(),
                "file": self.mobile_history_table.item(i, 1).text(),
                "size": self.mobile_history_table.item(i, 2).text(),
                "time": self.mobile_history_table.item(i, 3).text(),
            })
        with open("mobile_history.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

    # ---------- Tray & Shutdown ----------
    def _setup_tray(self, icon_path):
        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(QIcon(icon_path) if os.path.exists(icon_path) else self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        menu = QMenu()
        a_restore = QAction("Restore LANShare", self)
        a_restore.triggered.connect(self.showNormal)
        a_quit = QAction("Quit", self)
        a_quit.triggered.connect(self.quit_app)
        menu.addAction(a_restore)
        menu.addAction(a_quit)
        self.tray_icon.setContextMenu(menu)
        self.tray_icon.show()
        self.tray_icon.activated.connect(lambda reason: self.showNormal() if reason == QSystemTrayIcon.ActivationReason.DoubleClick else None)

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
        self.tray_icon.hide()
        event.accept()
        QApplication.quit()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
