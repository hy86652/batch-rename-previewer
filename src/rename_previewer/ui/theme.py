"""颜色、字体、图标与样式。颜色按用途命名，随系统的浅色或深色外观切换。

设计参考 https://github.com/dickwu/apple-design-skill 的色彩、层次和对比度建议。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import shiboken6
from PySide6.QtCore import QObject, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QProxyStyle, QStyle

ICON_PATH = Path(__file__).resolve().parent.parent / "assets" / "icon.png"


@dataclass(frozen=True)
class Colors:
    window: str  # 窗口底色
    card: str  # 承载内容的面板
    field: str  # 输入框、次要按钮
    field_hover: str
    segment: str  # 分段控件中选中的一段
    line: str  # 分隔线
    outline: str  # 复选框等控件的边框
    label: str
    label2: str  # 次要文字
    disabled: str
    accent: str  # 焦点框、图标
    accent_fill: str  # 主按钮
    accent_hover: str
    accent_text: str  # 蓝色文字
    accent_tint: str  # 新名称中改动部分的底色
    selection: str
    good: str
    warn: str
    warn_tint: str
    good_tint: str
    bad: str


LIGHT = Colors(
    window="#f2f2f7",
    card="#ffffff",
    field="#efeff1",
    field_hover="#e4e4e8",
    segment="#ffffff",
    line="#e5e5ea",
    outline="#8e8e93",
    label="#000000",
    label2="#606066",
    disabled="#8e8e93",
    accent="#007aff",
    accent_fill="#0071ec",
    accent_hover="#0062ce",
    accent_text="#0058ba",
    accent_tint="#d9eaff",
    selection="#e8f1fd",
    good="#1a6e32",
    warn="#8f4300",
    warn_tint="#fff3e0",
    good_tint="#e6f6ea",
    bad="#bf231b",
)
DARK = Colors(
    window="#1c1c1e",
    card="#2c2c2e",
    field="#3d3d40",
    field_hover="#4a4a4e",
    segment="#636366",
    line="#3f3f42",
    outline="#8e8e93",
    label="#ffffff",
    label2="#b4b4ba",
    disabled="#8e8e93",
    accent="#0a84ff",
    accent_fill="#0974df",
    accent_hover="#0a66c2",
    accent_text="#7dbcff",
    accent_tint="#1d3f66",
    selection="#363c46",
    good="#5fd97a",
    warn="#ffb866",
    warn_tint="#40321f",
    good_tint="#22392a",
    bad="#ff8a82",
)

colors = LIGHT
_refreshers: list[tuple[QObject, Callable[[], None]]] = []


def bind(owner: QObject, refresh: Callable[[], None]) -> None:
    """立即执行一次 refresh；以后语言或外观变化时再次执行，直到 owner 被销毁。"""
    _refreshers.append((owner, refresh))
    refresh()


def refresh_all() -> None:
    _refreshers[:] = [entry for entry in _refreshers if shiboken6.isValid(entry[0])]
    for owner, refresh in list(_refreshers):
        if shiboken6.isValid(owner):
            refresh()


def install(app: QApplication) -> None:
    app.setStyle(Style("Fusion"))
    font = QFont(["Segoe UI Variable Text", "Segoe UI", "Microsoft YaHei UI"])
    font.setPointSizeF(10)
    app.setFont(font)
    app.styleHints().colorSchemeChanged.connect(lambda scheme: _apply(app, scheme))
    _apply(app, app.styleHints().colorScheme())


def _apply(app: QApplication, scheme: Qt.ColorScheme) -> None:
    global colors
    colors = DARK if scheme == Qt.ColorScheme.Dark else LIGHT
    c = colors
    palette = QPalette()
    for role, value in (
        (QPalette.ColorRole.Window, c.window),
        (QPalette.ColorRole.Base, c.card),
        (QPalette.ColorRole.AlternateBase, c.card),
        (QPalette.ColorRole.Button, c.field),
        (QPalette.ColorRole.Text, c.label),
        (QPalette.ColorRole.WindowText, c.label),
        (QPalette.ColorRole.ButtonText, c.label),
        (QPalette.ColorRole.ToolTipBase, c.card),
        (QPalette.ColorRole.ToolTipText, c.label),
        (QPalette.ColorRole.PlaceholderText, c.label2),
        (QPalette.ColorRole.Highlight, c.accent_fill),
        (QPalette.ColorRole.HighlightedText, "#ffffff"),
        (QPalette.ColorRole.Link, c.accent_text),
    ):
        palette.setColor(role, QColor(value))
    for role in (
        QPalette.ColorRole.Text,
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.ButtonText,
    ):
        palette.setColor(QPalette.ColorGroup.Disabled, role, QColor(c.disabled))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet(c))
    refresh_all()


# 系统自带的图标字体：Windows 11 用前者，Windows 10 用后者，码位相同
_ICON_FONTS = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]
GLYPHS = {
    "open": "\ue8b7",
    "undo": "\ue7a7",
    "globe": "\ue774",
    "more": "\ue712",
    "up": "\ue70e",
    "down": "\ue70d",
    "remove": "\ue74d",
    "add": "\ue710",
    "close": "\ue711",
    "drop": "\ue8e5",
    "good": "\ue73e",
    "warn": "\ue7ba",
    "bad": "\uea39",
    "edit": "\ue70f",
}


def glyph_font(pixels: int) -> QFont:
    font = QFont(_ICON_FONTS)
    font.setPixelSize(pixels)
    return font


def glyph_icon(name: str, color: str, size: int = 16) -> QIcon:
    icon = QIcon()
    for mode, value in ((QIcon.Mode.Normal, color), (QIcon.Mode.Disabled, colors.disabled)):
        pixmap = QPixmap(size * 3, size * 3)
        pixmap.setDevicePixelRatio(3)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        painter.setFont(glyph_font(size))
        painter.setPen(QColor(value))
        painter.drawText(QRectF(0, 0, size, size), Qt.AlignmentFlag.AlignCenter, GLYPHS[name])
        painter.end()
        icon.addPixmap(pixmap, mode)
    return icon


class Style(QProxyStyle):
    """只替换 Fusion 中显得陈旧的小部件：复选框和下拉箭头。"""

    def drawPrimitive(self, element, option, painter, widget=None) -> None:
        primitive = QStyle.PrimitiveElement
        if element in (primitive.PE_IndicatorCheckBox, primitive.PE_IndicatorItemViewItemCheck):
            draw_checkbox(painter, QRectF(option.rect), option.state)
        elif element == primitive.PE_IndicatorArrowDown:
            draw_chevron(painter, QRectF(option.rect), option.state)
        else:
            super().drawPrimitive(element, option, painter, widget)

    def pixelMetric(self, metric, option=None, widget=None) -> int:
        if metric in (
            QStyle.PixelMetric.PM_IndicatorWidth,
            QStyle.PixelMetric.PM_IndicatorHeight,
        ):
            return 18
        return super().pixelMetric(metric, option, widget)


def draw_checkbox(painter: QPainter, area: QRectF, state: QStyle.StateFlag) -> None:
    side = min(area.width(), area.height(), 18) - 2
    box = QRectF(0, 0, side, side)
    box.moveCenter(area.center())
    enabled = bool(state & QStyle.StateFlag.State_Enabled)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    on = state & (QStyle.StateFlag.State_On | QStyle.StateFlag.State_NoChange)
    if on:
        fill = QColor(colors.accent_fill if enabled else colors.disabled)
        painter.setPen(QPen(fill, 1.2))
        painter.setBrush(fill)
    else:
        painter.setPen(QPen(QColor(colors.outline), 1.2))
        painter.setBrush(QColor(colors.card))
    painter.drawRoundedRect(box, 4.5, 4.5)
    if on:
        pen = QPen(QColor("#ffffff"), 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        x, y, u = box.x(), box.y(), side
        if state & QStyle.StateFlag.State_NoChange:
            points = [(0.27, 0.5), (0.73, 0.5)]
        else:
            points = [(0.25, 0.53), (0.43, 0.7), (0.76, 0.32)]
        painter.drawPolyline([QPointF(x + a * u, y + b * u) for a, b in points])
    if (
        state & QStyle.StateFlag.State_HasFocus
        and state & QStyle.StateFlag.State_KeyboardFocusChange
    ):
        painter.setPen(QPen(QColor(colors.accent), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(box.adjusted(-1, -1, 1, 1), 5, 5)
    painter.restore()


def draw_chevron(painter: QPainter, area: QRectF, state: QStyle.StateFlag) -> None:
    enabled = bool(state & QStyle.StateFlag.State_Enabled)
    center = area.center()
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(colors.label2 if enabled else colors.disabled), 1.5)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.drawPolyline(
        [center + QPointF(-3.5, -1.5), center + QPointF(0, 2), center + QPointF(3.5, -1.5)]
    )
    painter.restore()


def stylesheet(c: Colors) -> str:
    return f"""
* {{ outline: none; }}
QMainWindow, QDialog, QMessageBox, #root {{ background: {c.window}; }}
#card {{ background: {c.card}; border-radius: 14px; }}
#rule {{ background: {c.card}; border: 1px solid {c.line}; border-radius: 10px; }}
#scroll, #ruleList, #plain {{ background: transparent; border: none; }}

#title {{ font-size: 13pt; font-weight: 600; }}
#hero {{ font-size: 18pt; font-weight: 600; }}
#strong {{ font-weight: 600; }}
#muted, #caption {{ color: {c.label2}; }}
#caption {{ font-size: 9pt; }}
#hint {{ color: {c.warn}; font-size: 9pt; }}
#warning {{ color: {c.warn}; }}

#bar {{ border-radius: 10px; background: {c.good_tint}; }}
#bar[kind="warn"] {{ background: {c.warn_tint}; }}
#bar[kind="info"] {{ background: {c.accent_tint}; }}

QPushButton {{
    background: {c.field}; color: {c.label}; border: 2px solid transparent; border-radius: 8px;
    padding: 4px 12px; min-height: 22px;
}}
QPushButton:hover {{ background: {c.field_hover}; }}
QPushButton:pressed {{ background: {c.line}; }}
QPushButton:focus {{ border-color: {c.accent}; }}
QPushButton:disabled {{ color: {c.disabled}; background: transparent; }}
QPushButton::menu-indicator {{ width: 0; image: none; }}
QPushButton#primary {{
    background: {c.accent_fill}; color: #ffffff; font-weight: 600; padding: 6px 22px;
    border-radius: 10px; min-height: 24px;
}}
QPushButton#primary:hover {{ background: {c.accent_hover}; }}
QPushButton#primary:focus {{ border-color: {c.label}; }}
QPushButton#primary:disabled {{ background: {c.field}; color: {c.label2}; }}
QPushButton#link {{ background: transparent; color: {c.accent_text}; padding: 2px 6px; }}
QPushButton#link:hover {{ background: {c.field}; }}
QPushButton#menu {{ padding-right: 28px; }}
QPushButton#icon {{ background: transparent; padding: 3px 7px; }}
QPushButton#icon:hover {{ background: {c.field_hover}; }}

#segments {{ background: {c.field}; border-radius: 9px; }}
#segments QPushButton {{
    background: transparent; border: 2px solid transparent; border-radius: 7px; padding: 3px 14px;
    min-height: 20px; margin: 2px;
}}
#segments QPushButton:hover {{ background: {c.field_hover}; }}
#segments QPushButton:checked {{ background: {c.segment}; font-weight: 600; }}
#segments QPushButton:focus {{ border-color: {c.accent}; }}

QLineEdit, QSpinBox, QComboBox {{
    background: {c.field}; color: {c.label}; border: 2px solid transparent; border-radius: 8px;
    padding: 3px 8px; min-height: 22px; selection-background-color: {c.accent_fill};
    selection-color: #ffffff;
}}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
    border-color: {c.accent}; background: {c.card};
}}
QComboBox:hover {{ background: {c.field_hover}; }}
QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{ color: {c.disabled}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{
    background: {c.card}; border: 1px solid {c.line}; border-radius: 8px; padding: 4px;
    selection-background-color: {c.accent_fill}; selection-color: #ffffff;
}}
QMenu {{ background: {c.card}; border: 1px solid {c.line}; padding: 5px; }}
QMenu::item {{ padding: 6px 22px 6px 14px; border-radius: 5px; }}
QMenu::item:selected {{ background: {c.accent_fill}; color: #ffffff; }}
QMenu::item:disabled {{ color: {c.disabled}; background: transparent; }}
QMenu::separator {{ height: 1px; background: {c.line}; margin: 5px 8px; }}
QToolTip {{
    background: {c.card}; color: {c.label}; border: 1px solid {c.line}; padding: 5px;
}}

QTableView {{ background: transparent; border: none; selection-background-color: transparent; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: transparent; color: {c.label2}; border: none; border-bottom: 1px solid {c.line};
    padding: 6px 8px; font-size: 9pt;
}}
QProgressBar {{
    background: {c.field}; border: none; border-radius: 3px; max-height: 6px; min-height: 6px;
}}
QProgressBar::chunk {{ background: {c.accent_fill}; border-radius: 3px; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: {c.outline}; border-radius: 4px; }}
QScrollBar::handle:vertical {{ min-height: 32px; }}
QScrollBar::handle:horizontal {{ min-width: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none; border: none; width: 0; height: 0;
}}
QSplitter::handle {{ background: transparent; }}
"""
