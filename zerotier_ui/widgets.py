from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .icons import icon_pixmap, make_icon
from .theme import mono_font, network_status_indicator, palette


class Switch(QWidget):
    toggled = pyqtSignal(bool)

    def __init__(self, checked: bool = False, p: dict[str, str] | None = None, parent: QWidget | None = None):
        super().__init__(parent)
        self._checked = checked
        self._p = p or palette("dark")
        self.setFixedSize(40, 23)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def set_palette(self, p: dict[str, str]) -> None:
        self._p = p
        self.update()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool) -> None:
        checked = bool(checked)
        if self._checked != checked:
            self._checked = checked
            self.update()

    def set_busy(self, busy: bool) -> None:
        self.setEnabled(not busy)
        self.setCursor(
            Qt.CursorShape.WaitCursor if busy else Qt.CursorShape.PointingHandCursor
        )

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._checked = not self._checked
            self.update()
            self.toggled.emit(self._checked)
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = self._p
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        if not self.isEnabled():
            track = p["border"]
        elif self._checked:
            track = p["accent"]
        else:
            track = p["border"]
        painter.setBrush(QColor(track))
        painter.drawRoundedRect(QRectF(0, 0, 40, 23), 11.5, 11.5)
        painter.setBrush(QColor(self._p["on_accent"] if self._checked else "#f4f4f6"))
        knob_x = 20 if self._checked else 3
        painter.drawEllipse(QRectF(knob_x, 3, 17, 17))


class StatusBadge(QWidget):
    def __init__(self, text: str = "", color: str = "#34d399", parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self._color = color
        self.set_font_size(11)
        self._update_size()

    def set_font_size(self, size: int) -> None:
        self._font = QFont("Lato", size)
        self._font.setWeight(QFont.Weight.DemiBold)

    def set_status(self, text: str, color: str) -> None:
        self._text = text
        self._color = color
        self._update_size()
        self.update()

    def _update_size(self) -> None:
        fm = QFontMetrics(self._font)
        w = fm.horizontalAdvance(self._text) + 28
        h = max(22, fm.height() + 8)
        self.setFixedSize(w, h)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(self._color)
        bg.setAlpha(34)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg)
        painter.drawRoundedRect(QRectF(0, 0, self.width(), self.height()), self.height() / 2, self.height() / 2)
        painter.setBrush(QColor(self._color))
        painter.drawEllipse(QRectF(10, self.height() / 2 - 3, 6, 6))
        painter.setPen(QColor(self._color))
        painter.setFont(self._font)
        painter.drawText(QRectF(21, 0, self.width() - 22, self.height()), Qt.AlignmentFlag.AlignVCenter, self._text)


def small_icon_label(name: str, color: str, size: int = 16) -> QLabel:
    lbl = QLabel()
    lbl.setPixmap(icon_pixmap(name, color, size))
    lbl.setFixedSize(size + 2, size + 2)
    lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return lbl


class NetworkCard(QFrame):
    clicked_card = pyqtSignal(str)
    toggle_interface = pyqtSignal(str, bool)
    copy_id = pyqtSignal(str)
    leave_requested = pyqtSignal(str)

    def __init__(self, net: dict, iface_state: str, p: dict[str, str], selected: bool = False):
        super().__init__()
        self.setProperty("networkCard", True)
        self.setProperty("selected", selected)
        self._net = net
        self._nwid = net.get("id") or net.get("nwid") or ""
        self._iface = net.get("portDeviceName") or ""
        self._iface_state = iface_state
        self._p = p
        self._selected = selected
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(116)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._build()

    def _build(self) -> None:
        outer = QHBoxLayout(self)
        outer.setContentsMargins(14, 12, 14, 12)
        outer.setSpacing(12)

        self.stripe = QFrame()
        self.stripe.setFixedWidth(3)
        outer.addWidget(self.stripe)
        self._update_stripe()

        body = QVBoxLayout()
        body.setSpacing(5)
        outer.addLayout(body, 1)

        top = QHBoxLayout()
        top.setSpacing(10)
        name = self._net.get("name") or "Unnamed network"
        self.name_lbl = QLabel(name)
        self.name_lbl.setStyleSheet("font-size: 15px; font-weight: 700; background: transparent;")
        top.addWidget(self.name_lbl)
        top.addStretch(1)
        status = self._net.get("status", "UNKNOWN")
        badge_text, badge_color = network_status_indicator(status, self._iface_state, self._p)
        self.badge = StatusBadge(badge_text, badge_color)
        top.addWidget(self.badge)
        body.addLayout(top)

        mid = QHBoxLayout()
        mid.setSpacing(6)
        self.id_lbl = QLabel(self._nwid)
        self.id_lbl.setFont(mono_font(10))
        self.id_lbl.setStyleSheet(f"color: {self._p['muted']}; background: transparent;")
        mid.addWidget(self.id_lbl)
        self.copy_btn = QPushButton()
        self.copy_btn.setProperty("flat", True)
        self.copy_btn.setFixedSize(22, 20)
        self.copy_btn.setIcon(make_icon("copy", self._p["subtle"], 13))
        self.copy_btn.setToolTip("Copy network ID")
        self.copy_btn.clicked.connect(lambda: self.copy_id.emit(self._nwid))
        mid.addWidget(self.copy_btn)
        mid.addStretch(1)
        body.addLayout(mid)

        bottom = QHBoxLayout()
        bottom.setSpacing(8)
        ips = self._net.get("assignedAddresses") or []
        ip_text = ", ".join(ips) if ips else "No assigned addresses"
        self.ip_lbl = QLabel(ip_text)
        self.ip_lbl.setFont(mono_font(9))
        self.ip_lbl.setStyleSheet(f"color: {self._p['text']}; background: transparent;")
        bottom.addWidget(self.ip_lbl, 1)

        self.iface_lbl = QLabel(self._iface)
        self.iface_lbl.setFont(mono_font(9))
        is_up = self._iface_state.upper() == "UP"
        iface_col = self._p["success"] if is_up else self._p["warning"]
        self.iface_lbl.setStyleSheet(f"color: {iface_col}; font-weight: 700; background: transparent;")
        self.iface_lbl.setToolTip(f"Interface state: {self._iface_state or 'UNKNOWN'}")
        bottom.addWidget(self.iface_lbl)

        self.toggle_btn = QPushButton()
        self.toggle_btn.setProperty("flat", True)
        self.toggle_btn.setFixedSize(24, 22)
        up = self._iface_state.upper() == "UP"
        self.toggle_btn.setIcon(make_icon("power", self._p["success"] if up else self._p["subtle"], 15))
        self.toggle_btn.setToolTip("Bring interface down" if up else "Bring interface up")
        self.toggle_btn.clicked.connect(
            lambda: self.toggle_interface.emit(self._iface, self._iface_state.upper() != "UP")
        )
        bottom.addWidget(self.toggle_btn)

        body.addLayout(bottom)

        self.chevron = small_icon_label("chevron", self._p["subtle"], 16)
        outer.addWidget(self.chevron)

    def _update_stripe(self) -> None:
        is_up = self._iface_state.upper() == "UP"
        self.stripe.setVisible(self._selected or not is_up)
        color = self._p["accent"] if self._selected else self._p["warning"]
        self.stripe.setStyleSheet(f"background: {color}; border-radius: 1.5px; border: none;")

    def set_selected(self, selected: bool) -> None:
        self._selected = selected
        self.setProperty("selected", selected)
        self._update_stripe()
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked_card.emit(self._nwid)
        super().mouseReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        a_up = menu.addAction("Interface Up")
        a_down = menu.addAction("Interface Down")
        menu.addSeparator()
        a_copy = menu.addAction("Copy network ID")
        menu.addSeparator()
        a_leave = menu.addAction("Leave network")
        action = menu.exec(event.globalPos())
        if action == a_up:
            self.toggle_interface.emit(self._iface, True)
        elif action == a_down:
            self.toggle_interface.emit(self._iface, False)
        elif action == a_copy:
            self.copy_id.emit(self._nwid)
        elif action == a_leave:
            self.leave_requested.emit(self._nwid)
