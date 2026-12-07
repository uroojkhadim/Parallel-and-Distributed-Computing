"""Reusable GPUShare widgets: cards, charts, gauges, badges, logs, toasts."""

from __future__ import annotations

import math
from typing import Iterable, Sequence

from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme


class Card(QFrame):
    """White rounded surface used for every panel."""

    def __init__(self, title: str = "", parent: QWidget | None = None, spacing: int = 12) -> None:
        super().__init__(parent)
        self.setProperty("card", "true")
        self.setObjectName("Card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(18, 16, 18, 16)
        self._layout.setSpacing(spacing)
        self.title_label: QLabel | None = None
        if title:
            self.title_label = QLabel(title.upper())
            self.title_label.setProperty("role", "cardTitle")
            self._layout.addWidget(self.title_label)

    def body(self) -> QVBoxLayout:
        return self._layout

    def add(self, widget: QWidget) -> QWidget:
        self._layout.addWidget(widget)
        return widget


class StatCard(QFrame):
    """Metric tile: label, large value and optional caption/icon."""

    def __init__(
        self,
        title: str,
        value: str = "—",
        caption: str = "",
        accent: str = "primary",
        icon_name: str | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setProperty("card", "true")
        self._accent_key = accent
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(8)
        self.title_label = QLabel(title.upper())
        self.title_label.setProperty("role", "cardTitle")
        top.addWidget(self.title_label)
        top.addStretch(1)
        self.icon_label = QLabel()
        self.icon_label.setFixedSize(22, 22)
        if icon_name:
            self.icon_label.setPixmap(
                theme.icon(icon_name, theme.color(accent).name(), 20).pixmap(20, 20)
            )
        top.addWidget(self.icon_label)
        layout.addLayout(top)

        self.value_label = QLabel(value)
        self.value_label.setProperty("role", "statValue")
        layout.addWidget(self.value_label)

        self.caption_label = QLabel(caption)
        self.caption_label.setProperty("role", "hint")
        layout.addWidget(self.caption_label)

    def set_value(self, value: str, caption: str | None = None) -> None:
        self.value_label.setText(value)
        if caption is not None:
            self.caption_label.setText(caption)

    def set_caption(self, caption: str) -> None:
        self.caption_label.setText(caption)


class Badge(QLabel):
    """Small coloured status pill."""

    COLORS = {
        "neutral": ("surface_alt", "muted"),
        "info": ("primary_dim", "primary"),
        "success": ("success_dim", "success"),
        "warning": ("surface_alt", "warning"),
        "danger": ("danger_dim", "danger"),
    }

    def __init__(self, text: str = "", tone: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("Badge")
        self.set_tone(tone)
        self.setAlignment(Qt.AlignCenter)

    def set_tone(self, tone: str) -> None:
        bg_key, fg_key = self.COLORS.get(tone, self.COLORS["neutral"])
        p = theme.palette()
        self.setStyleSheet(
            f"#Badge {{ background: {p[bg_key]}; color: {p[fg_key]}; border-radius: 9px;"
            f" padding: 3px 10px; font-size: 11px; font-weight: 700; }}"
        )

    def set_status(self, text: str, tone: str = "neutral") -> None:
        self.setText(text.upper())
        self.set_tone(tone)


def status_tone(status: str) -> str:
    return {
        "completed": "success",
        "running": "info",
        "preparing": "info",
        "queued": "neutral",
        "paused": "warning",
        "failed": "danger",
        "cancelled": "neutral",
        "online": "success",
        "connected": "success",
        "offline": "danger",
        "disconnected": "danger",
        "idle": "neutral",
    }.get(status.lower(), "neutral")


class ChartWidget(QWidget):
    """Lightweight interactive line chart (accuracy / loss / hardware history)."""

    def __init__(
        self,
        title: str = "",
        x_label: str = "",
        y_label: str = "",
        percent: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.title = title
        self.x_label = x_label
        self.y_label = y_label
        self.percent = percent
        self.series: list[dict] = []
        self._hover_x: float | None = None
        self.setMinimumHeight(200)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)

    def set_series(self, series: Sequence[dict]) -> None:
        """series: [{"label": str, "color": "#hex", "points": [(x, y), ...]}]"""
        self.series = [dict(s) for s in series]
        self.update()

    def clear(self) -> None:
        self.series = []
        self._hover_x = None
        self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._hover_x = event.position().x()
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover_x = None
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["surface"]))
        painter.drawRoundedRect(rect, 12, 12)

        pad_left, pad_right, pad_top, pad_bottom = 52, 18, 34, 40
        plot = QRectF(
            rect.left() + pad_left,
            rect.top() + pad_top,
            max(10.0, rect.width() - pad_left - pad_right),
            max(10.0, rect.height() - pad_top - pad_bottom),
        )

        if self.title:
            painter.setPen(QColor(p["text"]))
            painter.setFont(theme.font(10, QFont.DemiBold))
            painter.drawText(
                QRectF(rect.left() + 16, rect.top() + 10, rect.width() - 32, 18),
                Qt.AlignLeft | Qt.AlignVCenter,
                self.title,
            )

        points_all = [pt for s in self.series for pt in s.get("points", [])]
        if len(points_all) < 1:
            painter.setPen(QColor(p["muted"]))
            painter.setFont(theme.font(10))
            painter.drawText(plot, Qt.AlignCenter, "Waiting for data…")
            painter.end()
            return

        xs = [pt[0] for pt in points_all]
        ys = [pt[1] for pt in points_all]
        x_min, x_max = min(xs), max(xs)
        if x_max == x_min:
            x_max = x_min + 1
        y_min, y_max = min(ys), max(ys)
        if self.percent:
            y_min, y_max = 0.0, 100.0
        else:
            span = y_max - y_min
            pad = span * 0.15 if span > 0 else max(abs(y_max) * 0.2, 0.1)
            y_min = max(0.0, y_min - pad) if y_min >= 0 else y_min - pad
            y_max = y_max + pad
            if y_max == y_min:
                y_max = y_min + 1
        x_min, x_max = max(0.0, x_min), max(1.0, x_max)

        def to_px(x: float, y: float) -> QPointF:
            px = plot.left() + (x - x_min) / (x_max - x_min) * plot.width()
            py = plot.bottom() - (y - y_min) / (y_max - y_min) * plot.height()
            return QPointF(px, py)

        # grid + y labels
        painter.setFont(theme.font(8))
        for i in range(5):
            fraction = i / 4
            y = plot.bottom() - fraction * plot.height()
            painter.setPen(QPen(QColor(p["grid"]), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            value = y_min + fraction * (y_max - y_min)
            label = f"{value:.0f}%" if self.percent else (f"{value:.3g}")
            painter.setPen(QColor(p["muted"]))
            painter.drawText(
                QRectF(rect.left() + 4, y - 9, pad_left - 12, 18),
                Qt.AlignRight | Qt.AlignVCenter,
                label,
            )

        # x labels
        ticks = 6
        for i in range(ticks):
            fraction = i / (ticks - 1)
            x = plot.left() + fraction * plot.width()
            value = x_min + fraction * (x_max - x_min)
            painter.setPen(QColor(p["muted"]))
            painter.drawText(
                QRectF(x - 26, plot.bottom() + 6, 52, 16), Qt.AlignCenter, f"{value:.0f}"
            )
        if self.x_label:
            painter.drawText(
                QRectF(plot.left(), rect.bottom() - 18, plot.width(), 16),
                Qt.AlignCenter,
                self.x_label,
            )

        # series
        for series in self.series:
            pts = series.get("points") or []
            if not pts:
                continue
            color = QColor(series.get("color", p["primary"]))
            path = QPainterPath()
            first = True
            for x, y in pts:
                px = to_px(float(x), float(y))
                if first:
                    path.moveTo(px)
                    first = False
                else:
                    path.lineTo(px)
            if series.get("fill", True) and len(pts) > 1:
                fill = QPainterPath(path)
                last = to_px(float(pts[-1][0]), float(pts[-1][1]))
                first_pt = to_px(float(pts[0][0]), float(pts[0][1]))
                fill.lineTo(QPointF(last.x(), plot.bottom()))
                fill.lineTo(QPointF(first_pt.x(), plot.bottom()))
                fill.closeSubpath()
                gradient = QLinearGradient(0, plot.top(), 0, plot.bottom())
                c1 = QColor(color)
                c1.setAlpha(60)
                c2 = QColor(color)
                c2.setAlpha(0)
                gradient.setColorAt(0, c1)
                gradient.setColorAt(1, c2)
                painter.setPen(Qt.NoPen)
                painter.setBrush(gradient)
                painter.drawPath(fill)
            pen = QPen(color, float(series.get("width", 2.2)))
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(path)
            if len(pts) <= 40:
                painter.setBrush(color)
                painter.setPen(QPen(QColor(p["surface"]), 1.4))
                for x, y in pts:
                    painter.drawEllipse(to_px(float(x), float(y)), 3.0, 3.0)

        # legend
        legend_x = plot.left()
        painter.setFont(theme.font(8))
        for series in self.series:
            label = series.get("label", "")
            if not label:
                continue
            color = QColor(series.get("color", p["primary"]))
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(legend_x, rect.top() + 15, 9, 3), 1.5, 1.5)
            painter.setPen(QColor(p["muted"]))
            width = painter.fontMetrics().horizontalAdvance(label)
            painter.drawText(QPointF(legend_x + 14, rect.top() + 21), label)
            legend_x += 30 + width

        # hover crosshair
        if self._hover_x is not None and plot.left() <= self._hover_x <= plot.right():
            painter.setPen(QPen(QColor(p["muted"]), 1, Qt.DashLine))
            painter.drawLine(
                QPointF(self._hover_x, plot.top()), QPointF(self._hover_x, plot.bottom())
            )
            fraction = (self._hover_x - plot.left()) / plot.width()
            x_value = x_min + fraction * (x_max - x_min)
            nearest = min(pts_all, key=lambda pt: abs(pt[0] - x_value))
            painter.setBrush(QColor(p["text"]))
            painter.setPen(Qt.NoPen)
            px = to_px(nearest[0], nearest[1])
            painter.drawEllipse(px, 4.0, 4.0)
            text = f"x {nearest[0]:.0f} · y {nearest[1]:.3g}"
            painter.setFont(theme.font(8, QFont.DemiBold))
            metrics = painter.fontMetrics()
            w = metrics.horizontalAdvance(text) + 16
            box = QRectF(min(self._hover_x + 10, rect.right() - w - 8), plot.top() + 4, w, 22)
            painter.setBrush(QColor(p["text"]))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(box, 6, 6)
            painter.setPen(QColor(p["surface"]))
            painter.drawText(box, Qt.AlignCenter, text)
        painter.end()


class BarChartWidget(QWidget):
    """Grouped bar chart used by the CPU vs GPU experiment comparison."""

    def __init__(self, title: str = "", value_suffix: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title = title
        self.value_suffix = value_suffix
        self.groups: list[str] = []
        self.series: list[dict] = []
        self.setMinimumHeight(220)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_data(self, groups: Sequence[str], series: Sequence[dict]) -> None:
        """series: [{"label": str, "color": str, "values": [float, ...]}]"""
        self.groups = list(groups)
        self.series = [dict(s) for s in series]
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(p["surface"]))
        painter.drawRoundedRect(rect, 12, 12)

        if self.title:
            painter.setPen(QColor(p["text"]))
            painter.setFont(theme.font(10, QFont.DemiBold))
            painter.drawText(
                QRectF(rect.left() + 16, rect.top() + 10, rect.width() - 32, 18),
                Qt.AlignLeft | Qt.AlignVCenter,
                self.title,
            )

        if not self.groups or not self.series:
            painter.setPen(QColor(p["muted"]))
            painter.setFont(theme.font(10))
            painter.drawText(rect, Qt.AlignCenter, "No measurements recorded yet")
            painter.end()
            return

        plot = QRectF(rect.left() + 54, rect.top() + 44, rect.width() - 74, rect.height() - 96)
        values = [v for s in self.series for v in s.get("values", []) if isinstance(v, (int, float))]
        y_max = max(values) if values else 1.0
        if y_max <= 0:
            y_max = 1.0
        y_max *= 1.15

        painter.setFont(theme.font(8))
        for i in range(5):
            fraction = i / 4
            y = plot.bottom() - fraction * plot.height()
            painter.setPen(QPen(QColor(p["grid"]), 1))
            painter.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            painter.setPen(QColor(p["muted"]))
            painter.drawText(
                QRectF(rect.left() + 4, y - 9, 44, 18),
                Qt.AlignRight | Qt.AlignVCenter,
                f"{y_max * fraction:.3g}",
            )

        group_width = plot.width() / max(len(self.groups), 1)
        bar_total = group_width * 0.62
        bar_width = bar_total / max(len(self.series), 1)
        for group_index, group in enumerate(self.groups):
            group_left = plot.left() + group_index * group_width
            for series_index, series in enumerate(self.series):
                values_list = series.get("values", [])
                if group_index >= len(values_list):
                    continue
                value = values_list[group_index] or 0.0
                height = (value / y_max) * plot.height()
                bar_rect = QRectF(
                    group_left + (group_width - bar_total) / 2 + series_index * bar_width + 2,
                    plot.bottom() - height,
                    max(3.0, bar_width - 4),
                    height,
                )
                color = QColor(series.get("color", p["primary"]))
                gradient = QLinearGradient(bar_rect.topLeft(), bar_rect.bottomLeft())
                gradient.setColorAt(0, color)
                faded = QColor(color)
                faded.setAlpha(160)
                gradient.setColorAt(1, faded)
                painter.setPen(Qt.NoPen)
                painter.setBrush(gradient)
                painter.drawRoundedRect(bar_rect, 4, 4)
                painter.setFont(theme.font(7))
                painter.setPen(QColor(p["muted"]))
                painter.drawText(
                    QRectF(bar_rect.left() - 6, bar_rect.top() - 15, bar_rect.width() + 12, 14),
                    Qt.AlignCenter,
                    f"{value:.2f}{self.value_suffix}" if value else "—",
                )
            painter.setFont(theme.font(8))
            painter.setPen(QColor(p["muted"]))
            painter.drawText(
                QRectF(group_left, plot.bottom() + 8, group_width, 18),
                Qt.AlignCenter,
                group,
            )

        legend_x = plot.left()
        painter.setFont(theme.font(8))
        for series in self.series:
            label = series.get("label", "")
            color = QColor(series.get("color", p["primary"]))
            painter.setPen(Qt.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(QRectF(legend_x, rect.top() + 18, 9, 9), 2, 2)
            painter.setPen(QColor(p["muted"]))
            painter.drawText(QPointF(legend_x + 14, rect.top() + 27), label)
            legend_x += 26 + painter.fontMetrics().horizontalAdvance(label)
        painter.end()


class RingGauge(QWidget):
    """Circular utilisation gauge used for CPU / GPU / RAM."""

    def __init__(
        self,
        label: str = "",
        value: float = 0.0,
        accent: str = "primary",
        caption: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.label = label
        self.caption = caption
        self._value = max(0.0, min(100.0, value))
        self._accent = accent
        self.setMinimumSize(120, 120)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_value(self, value: float | None, caption: str | None = None) -> None:
        self._value = 0.0 if value is None else max(0.0, min(100.0, float(value)))
        if caption is not None:
            self.caption = caption
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = theme.palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        size = min(self.width(), self.height()) - 12
        rect = QRectF((self.width() - size) / 2, (self.height() - size) / 2 - 6, size, size)
        thickness = max(7.0, size * 0.09)
        painter.setPen(QPen(QColor(p["surface_alt"]), thickness, Qt.SolidLine, Qt.RoundCap))
        painter.drawArc(rect, 0, 360 * 16)

        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, theme.color(self._accent))
        gradient.setColorAt(1.0, theme.color("accent"))
        pen = QPen(gradient, thickness, Qt.SolidLine, Qt.RoundCap)
        painter.setPen(pen)
        span = int(-self._value / 100.0 * 360 * 16)
        painter.drawArc(rect, 90 * 16, span)

        painter.setPen(QColor(p["text"]))
        painter.setFont(theme.font(15, QFont.Bold))
        painter.drawText(
            QRectF(rect.left(), rect.center().y() - 22, rect.width(), 28),
            Qt.AlignCenter,
            f"{self._value:.0f}%",
        )
        painter.setPen(QColor(p["muted"]))
        painter.setFont(theme.font(8, QFont.DemiBold))
        painter.drawText(
            QRectF(rect.left(), rect.center().y() + 4, rect.width(), 16),
            Qt.AlignCenter,
            self.label.upper(),
        )
        if self.caption:
            painter.setFont(theme.font(8))
            painter.drawText(
                QRectF(0, rect.bottom() + 4, self.width(), 18),
                Qt.AlignCenter,
                self.caption,
            )
        painter.end()


class LogView(QPlainTextEdit):
    """Monospace, read-only log console with an auto-scroll cap."""

    def __init__(self, parent: QWidget | None = None, max_lines: int = 1500) -> None:
        super().__init__(parent)
        self.setReadOnly(True)
        self.setMaximumBlockCount(max_lines)
        self.setPlaceholderText("No log output yet.")
        self.setStyleSheet(
            "QPlainTextEdit { font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 12px; }"
        )

    def append_line(self, line: str) -> None:
        self.appendPlainText(line)

    def set_lines(self, lines: Iterable[str]) -> None:
        text = "\n".join(lines)
        if self.toPlainText() != text:
            self.setPlainText(text)
            self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())


class Toast(QFrame):
    """Transient notification banner pinned to the bottom-right of a window."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setProperty("card", "true")
        self.setObjectName("Toast")
        self.setVisible(False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        self.icon_label = QLabel()
        layout.addWidget(self.icon_label)
        self.text_label = QLabel("")
        self.text_label.setWordWrap(True)
        layout.addWidget(self.text_label, 1)
        close = QPushButton("✕")
        close.setFixedSize(22, 22)
        close.setCursor(Qt.PointingHandCursor)
        close.setStyleSheet("QPushButton { border:none; background:transparent; color:#64748b; }")
        close.clicked.connect(self.hide)
        layout.addWidget(close)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)

    def show_message(self, message: str, tone: str = "info", duration: int = 5000) -> None:
        p = theme.palette()
        bg_key = {"success": "success_dim", "danger": "danger_dim", "warning": "surface_alt", "info": "primary_dim"}.get(
            tone, "surface_alt"
        )
        fg_key = {"success": "success", "danger": "danger", "warning": "warning", "info": "primary"}.get(tone, "text")
        icon_name = {"success": "check", "danger": "alert", "warning": "alert", "info": "check"}.get(tone, "check")
        self.text_label.setText(message)
        self.text_label.setStyleSheet(f"color: {p[fg_key]}; font-weight: 600;")
        self.icon_label.setPixmap(theme.icon(icon_name, p[fg_key], 18).pixmap(18, 18))
        self.setStyleSheet(
            f"#Toast {{ background: {p[bg_key]}; border: 1px solid {p[fg_key]}; border-radius: 12px; }}"
        )
        self.setFixedWidth(min(420, max(260, self.parent().width() - 80)))
        self.adjustSize()
        self._reposition()
        self.setVisible(True)
        self.raise_()
        self._effect.setOpacity(0.0)
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._timer.start(duration)

    def _reposition(self) -> None:
        if not self.parent():
            return
        parent = self.parent()
        margin = 22
        self.move(
            max(margin, parent.width() - self.width() - margin),
            max(margin, parent.height() - self.height() - margin),
        )


class EmptyState(QWidget):
    """Centered empty-state block with an icon, message and optional action."""

    def __init__(
        self,
        message: str,
        hint: str = "",
        icon_name: str = "dataset",
        action_text: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignCenter)
        layout.setSpacing(10)
        icon_label = QLabel()
        icon_label.setPixmap(theme.icon(icon_name, theme.palette()["muted"], 44).pixmap(44, 44))
        icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon_label)
        title = QLabel(message)
        title.setProperty("role", "sectionTitle")
        title.setAlignment(Qt.AlignCenter)
        title.setWordWrap(True)
        layout.addWidget(title)
        if hint:
            hint_label = QLabel(hint)
            hint_label.setProperty("role", "hint")
            hint_label.setAlignment(Qt.AlignCenter)
            hint_label.setWordWrap(True)
            layout.addWidget(hint_label)
        self.action_button: QPushButton | None = None
        if action_text:
            self.action_button = QPushButton(action_text)
            self.action_button.setProperty("variant", "primary")
            self.action_button.setCursor(Qt.PointingHandCursor)
            layout.addWidget(self.action_button, 0, Qt.AlignHCenter)


class PageHeader(QWidget):
    """Page title row with subtitle and right-side actions."""

    def __init__(self, title: str, subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        text_column = QVBoxLayout()
        text_column.setSpacing(2)
        self.title_label = QLabel(title)
        self.title_label.setProperty("role", "pageTitle")
        text_column.addWidget(self.title_label)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setProperty("role", "pageSubtitle")
        text_column.addWidget(self.subtitle_label)
        layout.addLayout(text_column, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(8)
        layout.addLayout(self.actions)

    def add_action(self, widget: QWidget) -> QWidget:
        self.actions.addWidget(widget)
        return widget


class KeyValueRow(QWidget):
    def __init__(self, key: str, value: str = "—", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        self.key_label = QLabel(key)
        self.key_label.setProperty("role", "muted")
        self.value_label = QLabel(value)
        self.value_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        layout.addWidget(self.key_label)
        layout.addStretch(1)
        layout.addWidget(self.value_label)

    def set_value(self, value: str) -> None:
        self.value_label.setText(value)


def divider() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.palette()['border']}; border: none;")
    return line


def icon_button(name: str, tooltip: str = "", size: int = 18) -> QPushButton:
    button = QPushButton()
    button.setIcon(theme.icon(name, theme.palette()["muted"], size))
    button.setIconSize(QSize(size, size))
    button.setFixedSize(32, 32)
    button.setToolTip(tooltip)
    button.setCursor(Qt.PointingHandCursor)
    button.setProperty("variant", "chip")
    return button
