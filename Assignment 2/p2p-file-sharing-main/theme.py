from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QGraphicsDropShadowEffect

LIGHT_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #F8FAFC;
    color: #0F172A;
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 13px;
}
QFrame#sidebar {
    background-color: #FFFFFF;
    border-right: 1px solid #E2E8F0;
}
QLabel#appLogo {
    font-size: 18px;
    font-weight: 700;
    color: #2563EB;
}
QLabel#appTagline {
    font-size: 11px;
    color: #64748B;
}
QPushButton#navBtn {
    text-align: left;
    padding: 10px 14px;
    border: none;
    border-radius: 8px;
    background-color: transparent;
    color: #475569;
    font-weight: 500;
    font-size: 13px;
}
QPushButton#navBtn:hover {
    background-color: #F1F5F9;
    color: #0F172A;
}
QPushButton#navBtn[active="true"] {
    background-color: #EFF6FF;
    color: #2563EB;
    font-weight: 600;
}
QFrame#card {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 12px;
}
QFrame#dropZone {
    background-color: #F8FAFC;
    border: 2px dashed #94A3B8;
    border-radius: 12px;
}
QFrame#dropZone:hover {
    border-color: #2563EB;
    background-color: #EFF6FF;
}
QLabel#pageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #0F172A;
}
QLabel#pageSubtitle {
    font-size: 13px;
    color: #64748B;
}
QLabel#cardTitle {
    font-size: 14px;
    font-weight: 600;
    color: #0F172A;
}
QLabel#statValue {
    font-size: 18px;
    font-weight: 700;
    color: #0F172A;
}
QLabel#mutedLabel {
    color: #64748B;
    font-size: 12px;
}
QLabel#badgeSuccess {
    background-color: #DCFCE7;
    color: #16A34A;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
    font-size: 12px;
}
QLabel#badgeError {
    background-color: #FEE2E2;
    color: #DC2626;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
    font-size: 12px;
}
QLabel#badgeInfo {
    background-color: #DBEAFE;
    color: #2563EB;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 7px 14px;
    color: #0F172A;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #F1F5F9;
    border-color: #94A3B8;
}
QPushButton:disabled {
    background-color: #F1F5F9;
    color: #94A3B8;
    border-color: #E2E8F0;
}
QPushButton#primaryBtn {
    background-color: #2563EB;
    border: 1px solid #1D4ED8;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #1D4ED8;
}
QPushButton#primaryBtn:disabled {
    background-color: #93C5FD;
    border-color: #93C5FD;
    color: #FFFFFF;
}
QPushButton#successBtn {
    background-color: #16A34A;
    border: 1px solid #15803D;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#successBtn:hover {
    background-color: #15803D;
}
QPushButton#dangerBtn {
    background-color: #DC2626;
    border: 1px solid #B91C1C;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#dangerBtn:hover {
    background-color: #B91C1C;
}
QLineEdit, QTextEdit, QComboBox {
    background-color: #FFFFFF;
    border: 1px solid #CBD5E1;
    border-radius: 8px;
    padding: 6px 10px;
    color: #0F172A;
}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {
    border-color: #2563EB;
}
QTableWidget, QListWidget {
    background-color: #FFFFFF;
    border: 1px solid #E2E8F0;
    border-radius: 8px;
    gridline-color: #F1F5F9;
    color: #0F172A;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 6px;
}
QListWidget::item:selected {
    background-color: #EFF6FF;
    color: #2563EB;
}
QHeaderView::section {
    background-color: #F8FAFC;
    color: #475569;
    border: none;
    border-bottom: 1px solid #E2E8F0;
    padding: 6px 8px;
    font-weight: 600;
}
QProgressBar {
    border: 1px solid #E2E8F0;
    background-color: #F1F5F9;
    border-radius: 6px;
    text-align: center;
    color: #0F172A;
    min-height: 18px;
}
QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border: 1px solid #94A3B8;
    border-radius: 4px;
    background-color: #FFFFFF;
}
QCheckBox::indicator:checked {
    background-color: #2563EB;
    border-color: #2563EB;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
"""

DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0F172A;
    color: #F8FAFC;
    font-family: 'Segoe UI', Arial, sans-serif;
    font-size: 13px;
}
QFrame#sidebar {
    background-color: #1E293B;
    border-right: 1px solid #334155;
}
QLabel#appLogo {
    font-size: 18px;
    font-weight: 700;
    color: #60A5FA;
}
QLabel#appTagline {
    font-size: 11px;
    color: #94A3B8;
}
QPushButton#navBtn {
    text-align: left;
    padding: 10px 14px;
    border: none;
    border-radius: 8px;
    background-color: transparent;
    color: #CBD5E1;
    font-weight: 500;
    font-size: 13px;
}
QPushButton#navBtn:hover {
    background-color: #334155;
    color: #FFFFFF;
}
QPushButton#navBtn[active="true"] {
    background-color: #1D4ED8;
    color: #FFFFFF;
    font-weight: 600;
}
QFrame#card {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 12px;
}
QFrame#dropZone {
    background-color: #0F172A;
    border: 2px dashed #475569;
    border-radius: 12px;
}
QFrame#dropZone:hover {
    border-color: #60A5FA;
    background-color: #1E293B;
}
QLabel#pageTitle {
    font-size: 20px;
    font-weight: 700;
    color: #F8FAFC;
}
QLabel#pageSubtitle {
    font-size: 13px;
    color: #94A3B8;
}
QLabel#cardTitle {
    font-size: 14px;
    font-weight: 600;
    color: #F8FAFC;
}
QLabel#statValue {
    font-size: 18px;
    font-weight: 700;
    color: #F8FAFC;
}
QLabel#mutedLabel {
    color: #94A3B8;
    font-size: 12px;
}
QLabel#badgeSuccess {
    background-color: #14532D;
    color: #4ADE80;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
    font-size: 12px;
}
QLabel#badgeError {
    background-color: #7F1D1D;
    color: #FCA5A5;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
    font-size: 12px;
}
QLabel#badgeInfo {
    background-color: #1E3A8A;
    color: #93C5FD;
    border-radius: 10px;
    padding: 3px 10px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton {
    background-color: #1E293B;
    border: 1px solid #475569;
    border-radius: 8px;
    padding: 7px 14px;
    color: #F8FAFC;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #334155;
}
QPushButton:disabled {
    background-color: #1E293B;
    color: #64748B;
    border-color: #334155;
}
QPushButton#primaryBtn {
    background-color: #2563EB;
    border: 1px solid #1D4ED8;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #1D4ED8;
}
QPushButton#primaryBtn:disabled {
    background-color: #1E3A8A;
    border-color: #1E3A8A;
    color: #94A3B8;
}
QPushButton#successBtn {
    background-color: #16A34A;
    border: 1px solid #15803D;
    color: #FFFFFF;
    font-weight: 600;
}
QPushButton#dangerBtn {
    background-color: #DC2626;
    border: 1px solid #B91C1C;
    color: #FFFFFF;
    font-weight: 600;
}
QLineEdit, QTextEdit, QComboBox {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 6px 10px;
    color: #F8FAFC;
}
QTableWidget, QListWidget {
    background-color: #0F172A;
    border: 1px solid #334155;
    border-radius: 8px;
    gridline-color: #1E293B;
    color: #F8FAFC;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 6px;
}
QListWidget::item:selected {
    background-color: #1E3A8A;
    color: #FFFFFF;
}
QHeaderView::section {
    background-color: #1E293B;
    color: #CBD5E1;
    border: none;
    border-bottom: 1px solid #334155;
    padding: 6px 8px;
    font-weight: 600;
}
QProgressBar {
    border: 1px solid #334155;
    background-color: #0F172A;
    border-radius: 6px;
    text-align: center;
    color: #F8FAFC;
    min-height: 18px;
}
QProgressBar::chunk {
    background-color: #2563EB;
    border-radius: 5px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border: 1px solid #64748B;
    border-radius: 4px;
    background-color: #0F172A;
}
QCheckBox::indicator:checked {
    background-color: #2563EB;
    border-color: #2563EB;
}
QScrollArea {
    border: none;
    background-color: transparent;
}
"""


def apply_card_shadow(widget):
    """Apply a subtle elevation shadow to a rounded card."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(18)
    shadow.setOffset(0, 3)
    shadow.setColor(QColor(15, 23, 42, 18))
    widget.setGraphicsEffect(shadow)
