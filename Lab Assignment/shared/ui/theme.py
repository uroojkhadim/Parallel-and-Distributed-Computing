"""GPUShare visual identity: palette, typography, icons and Qt stylesheets."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

LIGHT = {
    "bg": "#f4f7fb",
    "surface": "#ffffff",
    "surface_alt": "#f8fafc",
    "border": "#e2e8f2",
    "text": "#0f172a",
    "muted": "#64748b",
    "primary": "#2563eb",
    "primary_dim": "#dbeafe",
    "accent": "#06b6d4",
    "accent_dim": "#cffafe",
    "success": "#10b981",
    "success_dim": "#d1fae5",
    "warning": "#f59e0b",
    "danger": "#ef4444",
    "danger_dim": "#fee2e2",
    "sidebar": "#0b1b33",
    "sidebar_text": "#c7d7ee",
    "sidebar_active": "#1d4ed8",
    "grid": "#eef2f9",
}

DARK = {
    "bg": "#080f1d",
    "surface": "#111a2c",
    "surface_alt": "#152136",
    "border": "#22304a",
    "text": "#e6edf9",
    "muted": "#93a4be",
    "primary": "#4d8dff",
    "primary_dim": "#15294a",
    "accent": "#22d3ee",
    "accent_dim": "#0e3440",
    "success": "#34d399",
    "success_dim": "#0d3b2e",
    "warning": "#fbbf24",
    "danger": "#f87171",
    "danger_dim": "#3f1d1d",
    "sidebar": "#070c17",
    "sidebar_text": "#a9bcd8",
    "sidebar_active": "#2563eb",
    "grid": "#1b2942",
}

_current = dict(LIGHT)


def palette() -> dict:
    return _current


def set_theme(name: str) -> dict:
    global _current
    _current = dict(DARK if name == "dark" else LIGHT)
    return _current


def theme_name() -> str:
    return "dark" if _current is DARK else "light"


def color(key: str) -> QColor:
    return QColor(_current.get(key, "#000000"))


# ------------------------------------------------------------------------- icons
ICON_PATHS = {
    "dashboard": "M4 4h7v7H4zM13 4h7v4h-7zM13 10h7v10h-7zM4 13h7v7H4z",
    "dataset": "M3 6a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
    "training": "M12 3v3m0 12v3M4.2 7.5l2.6 1.5m10.4 6l2.6 1.5M4.2 16.5l2.6-1.5m10.4-6 2.6-1.5M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
    "monitor": "M3 5h18v11H3zM8 20h8M12 16v4",
    "results": "M5 3h9l5 5v13H5zM14 3v5h5M8 13h8M8 17h5",
    "history": "M3 12a9 9 0 1 0 3-6.7M3 4v5h5M12 8v4l3 2",
    "settings": "M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1A1.7 1.7 0 0 0 4.6 9a1.7 1.7 0 0 0-.3-1.9l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.9.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.9V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z",
    "server": "M3 4h18v6H3zM3 14h18v6H3zM7 7h.01M7 17h.01",
    "experiments": "M9 3h6M10 3v6L5 19a2 2 0 0 0 1.8 3h10.4A2 2 0 0 0 19 19l-5-10V3M8 14h8",
    "play": "M7 4l13 8-13 8z",
    "stop": "M6 6h12v12H6z",
    "upload": "M12 16V4m0 0L7 9m5-5 5 5M4 17v3h16v-3",
    "download": "M12 4v12m0 0 5-5m-5 5-5-5M4 17v3h16v-3",
    "refresh": "M21 12a9 9 0 1 1-3-6.7M21 4v5h-5",
    "chip": "M7 7h10v10H7zM4 10h3m-3 4h3m10-4h3m-3 4h3M10 4v3m4-3v3m-4 10v3m4-3v3",
    "network": "M12 3v6m0 0a3 3 0 1 0 0 6 3 3 0 0 0 0-6zM5 21v-3a3 3 0 0 1 3-3h8a3 3 0 0 1 3 3v3",
    "check": "M4 12l5 5L20 6",
    "alert": "M12 3 2 20h20L12 3zM12 9v5m0 3h.01",
    "cpu": "M6 6h12v12H6zM9 9h6v6H9zM9 2v4m6-4v4M9 18v4m6-4v4M2 9h4m-4 6h4m12-6h4m-4 6h4",
}


def icon(name: str, color_hex: str | None = None, size: int = 22) -> QIcon:
    """Build an SVG-stroked icon so it adapts to the active theme."""
    stroke = color_hex or _current["sidebar_text"]
    path = ICON_PATHS.get(name, ICON_PATHS["dashboard"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="{size}" height="{size}">'
        f'<g fill="none" stroke="{stroke}" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">'
        f'<path d="{path}"/></g></svg>'
    )
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return QIcon(pixmap)


def app_icon_pixmap(size: int = 256) -> QPixmap:
    """GPUShare logo: rounded gradient tile with a stylised GPU/chip mark."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    from PySide6.QtGui import QLinearGradient, QPen

    gradient = QLinearGradient(0, 0, size, size)
    gradient.setColorAt(0.0, QColor("#1d4ed8"))
    gradient.setColorAt(0.6, QColor("#2563eb"))
    gradient.setColorAt(1.0, QColor("#06b6d4"))
    painter.setBrush(gradient)
    painter.setPen(Qt.NoPen)
    radius = size * 0.22
    painter.drawRoundedRect(QRectF(0, 0, size, size), radius, radius)

    pen = QPen(QColor(255, 255, 255, 235))
    pen.setWidthF(size * 0.045)
    pen.setCapStyle(Qt.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.NoBrush)
    inset = size * 0.30
    painter.drawRoundedRect(QRectF(inset, inset, size - 2 * inset, size - 2 * inset), size * 0.06, size * 0.06)
    core = size * 0.42
    painter.drawRect(QRectF(core, core, size - 2 * core, size - 2 * core))
    # pins
    for i in range(3):
        offset = size * (0.38 + 0.12 * i)
        painter.drawLine(offset, size * 0.20, offset, inset)
        painter.drawLine(offset, size - inset, offset, size * 0.80)
        painter.drawLine(size * 0.20, offset, inset, offset)
        painter.drawLine(size - inset, offset, size * 0.80, offset)
    painter.end()
    return pixmap


def logo_icon() -> QIcon:
    icon_obj = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        icon_obj.addPixmap(app_icon_pixmap(size))
    return icon_obj


def font(size: int = 10, weight: QFont.Weight = QFont.Normal) -> QFont:
    f = QFont("Segoe UI Variable", size)
    f.setStyleStrategy(QFont.PreferAntialias)
    if not f.exactMatch():
        f = QFont("Segoe UI", size)
    f.setWeight(weight)
    return f


# -------------------------------------------------------------------- stylesheet
def stylesheet(name: str | None = None) -> str:
    p = dict(DARK if (name or theme_name()) == "dark" else LIGHT)
    return f"""
    * {{ font-family: 'Segoe UI Variable', 'Segoe UI', 'Inter', sans-serif; outline: none; }}
    QWidget {{ color: {p['text']}; font-size: 13px; }}
    QMainWindow, #Root {{ background: {p['bg']}; }}
    #ContentArea {{ background: {p['bg']}; }}

    /* ---------------------------------------------------------- sidebar */
    #Sidebar {{ background: {p['sidebar']}; border: none; }}
    #Sidebar QLabel {{ color: {p['sidebar_text']}; }}
    #BrandTitle {{ color: #ffffff; font-size: 19px; font-weight: 700; letter-spacing: .3px; }}
    #BrandSubtitle {{ color: #7f9bc4; font-size: 10px; letter-spacing: .6px; }}
    #NavSection {{ color: #5d789f; font-size: 10px; font-weight: 700; letter-spacing: 1.2px; }}
    #SidebarNav QPushButton {{
        color: {p['sidebar_text']};
        background: transparent;
        border: none;
        border-radius: 9px;
        padding: 9px 12px;
        text-align: left;
        font-size: 13px;
        font-weight: 500;
    }}
    #SidebarNav QPushButton:hover {{ background: rgba(255,255,255,0.07); color: #ffffff; }}
    #SidebarNav QPushButton:checked {{
        background: {p['sidebar_active']}; color: #ffffff; font-weight: 600;
    }}
    #SidebarFooter {{ color: #6b86ad; font-size: 11px; }}

    /* ------------------------------------------------------------ cards */
    QFrame[card="true"] {{
        background: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 14px;
    }}
    QFrame[card="flat"] {{
        background: {p['surface_alt']};
        border: 1px solid {p['border']};
        border-radius: 12px;
    }}
    QLabel[role="cardTitle"] {{ font-size: 12px; font-weight: 600; color: {p['muted']}; letter-spacing: .3px; }}
    QLabel[role="statValue"] {{ font-size: 26px; font-weight: 700; color: {p['text']}; }}
    QLabel[role="statSmall"] {{ font-size: 20px; font-weight: 600; color: {p['text']}; }}
    QLabel[role="pageTitle"] {{ font-size: 24px; font-weight: 700; color: {p['text']}; }}
    QLabel[role="pageSubtitle"] {{ font-size: 13px; color: {p['muted']}; }}
    QLabel[role="sectionTitle"] {{ font-size: 15px; font-weight: 600; color: {p['text']}; }}
    QLabel[role="muted"] {{ color: {p['muted']}; }}
    QLabel[role="hint"] {{ color: {p['muted']}; font-size: 12px; }}
    QLabel[role="mono"] {{ font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 12px; color: {p['muted']}; }}

    /* ---------------------------------------------------------- buttons */
    QPushButton {{
        background: {p['surface']};
        color: {p['text']};
        border: 1px solid {p['border']};
        border-radius: 9px;
        padding: 8px 16px;
        font-weight: 600;
        font-size: 13px;
    }}
    QPushButton:hover {{ border-color: {p['primary']}; color: {p['primary']}; }}
    QPushButton:pressed {{ background: {p['surface_alt']}; }}
    QPushButton:disabled {{ color: {p['muted']}; background: {p['surface_alt']}; border-color: {p['border']}; }}
    QPushButton[variant="primary"] {{
        background: {p['primary']}; color: #ffffff; border: 1px solid {p['primary']}; padding: 9px 20px;
    }}
    QPushButton[variant="primary"]:hover {{ background: {p['sidebar_active']}; border-color: {p['sidebar_active']}; color: #ffffff; }}
    QPushButton[variant="primary"]:disabled {{ background: {p['primary_dim']}; border-color: {p['primary_dim']}; color: {p['muted']}; }}
    QPushButton[variant="accent"] {{
        background: {p['accent']}; color: #04252c; border: 1px solid {p['accent']}; padding: 9px 20px;
    }}
    QPushButton[variant="accent"]:hover {{ background: {p['accent']}; color: #03272e; }}
    QPushButton[variant="danger"] {{ color: {p['danger']}; border-color: {p['danger']}; }}
    QPushButton[variant="danger"]:hover {{ background: {p['danger']}; color: #ffffff; }}
    QPushButton[variant="ghost"] {{ background: transparent; border: none; color: {p['primary']}; padding: 6px 8px; }}
    QPushButton[variant="ghost"]:hover {{ color: {p['sidebar_active']}; }}
    QPushButton[variant="chip"] {{
        background: {p['surface_alt']}; border: 1px solid {p['border']}; border-radius: 8px;
        padding: 6px 12px; font-weight: 500; color: {p['muted']};
    }}
    QPushButton[variant="chip"]:checked {{ background: {p['primary_dim']}; color: {p['primary']}; border-color: {p['primary']}; }}

    /* ------------------------------------------------------------ inputs */
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit, QTextEdit {{
        background: {p['surface']};
        border: 1px solid {p['border']};
        border-radius: 8px;
        padding: 7px 10px;
        selection-background-color: {p['primary']};
        selection-color: #ffffff;
        font-size: 13px;
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus {{
        border-color: {p['primary']};
    }}
    QLineEdit:disabled, QComboBox:disabled {{ color: {p['muted']}; background: {p['surface_alt']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{
        background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 8px;
        selection-background-color: {p['primary_dim']}; selection-color: {p['primary']}; padding: 4px;
    }}
    QSpinBox::up-button, QDoubleSpinBox::up-button,
    QSpinBox::down-button, QDoubleSpinBox::down-button {{ width: 16px; border: none; background: transparent; }}
    QCheckBox {{ spacing: 8px; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {p['border']}; background: {p['surface']}; }}
    QCheckBox::indicator:checked {{ background: {p['primary']}; border-color: {p['primary']}; }}
    QSlider::groove:horizontal {{ height: 5px; background: {p['border']}; border-radius: 3px; }}
    QSlider::handle:horizontal {{ background: {p['primary']}; width: 15px; height: 15px; margin: -6px 0; border-radius: 8px; }}

    /* ----------------------------------------------------------- progress */
    QProgressBar {{
        background: {p['surface_alt']}; border: none; border-radius: 6px; height: 10px; text-align: center;
        color: {p['muted']}; font-size: 11px;
    }}
    QProgressBar::chunk {{
        border-radius: 6px;
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {p['primary']}, stop:1 {p['accent']});
    }}
    QProgressBar[thin="true"] {{ height: 6px; }}

    /* -------------------------------------------------------------- tables */
    QTableWidget, QTableView {{
        background: {p['surface']}; alternate-background-color: {p['surface_alt']};
        border: 1px solid {p['border']}; border-radius: 12px; gridline-color: {p['grid']};
        selection-background-color: {p['primary_dim']}; selection-color: {p['primary']};
    }}
    QHeaderView::section {{
        background: {p['surface_alt']}; color: {p['muted']}; border: none;
        border-bottom: 1px solid {p['border']}; padding: 9px 10px; font-weight: 600; font-size: 12px;
    }}
    QTableWidget::item {{ padding: 6px 8px; border: none; }}
    QTableCornerButton::section {{ background: {p['surface_alt']}; border: none; }}

    /* -------------------------------------------------------------- misc */
    QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; margin: 4px 2px; }}
    QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 5px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {p['muted']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px 4px; }}
    QScrollBar::handle:horizontal {{ background: {p['border']}; border-radius: 5px; min-width: 30px; }}
    QTabWidget::pane {{ border: none; background: transparent; }}
    QTabBar::tab {{
        background: transparent; color: {p['muted']}; padding: 8px 16px; margin-right: 4px;
        border-radius: 8px; font-weight: 600;
    }}
    QTabBar::tab:selected {{ background: {p['primary_dim']}; color: {p['primary']}; }}
    QTabBar::tab:hover {{ color: {p['primary']}; }}
    QGroupBox {{
        border: 1px solid {p['border']}; border-radius: 12px; margin-top: 14px; padding: 14px 12px 12px;
        background: {p['surface']}; font-weight: 600;
    }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 14px; padding: 0 6px; color: {p['muted']}; }}
    QToolTip {{
        background: {p['text']}; color: {p['surface']}; border: none; border-radius: 6px; padding: 6px 9px;
    }}
    QSplitter::handle {{ background: transparent; }}
    QMenu {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 4px; }}
    QMenu::item {{ padding: 7px 18px; border-radius: 6px; }}
    QMenu::item:selected {{ background: {p['primary_dim']}; color: {p['primary']}; }}
    QMessageBox {{ background: {p['surface']}; }}
    QMessageBox QLabel {{ color: {p['text']}; }}
    #Badge {{
        border-radius: 9px; padding: 3px 9px; font-size: 11px; font-weight: 700;
    }}
    """
