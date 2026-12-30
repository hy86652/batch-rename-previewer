"""可复用的小控件。所有文字都通过 bind 设置，切换语言时会自动更新。"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QStyle,
    QVBoxLayout,
    QWidget,
)

from ..i18n import Text, tr
from . import theme
from .theme import bind

Options = Sequence[tuple[Text | str, Any]]


def label(key: str | None = None, style: str = "", wrap: bool = False) -> QLabel:
    widget = QLabel()
    widget.setObjectName(style)
    widget.setWordWrap(wrap)
    if key:
        bind(widget, lambda: widget.setText(tr(key)))
    return widget


def button(key: str, on_click: Callable[[], Any] | None = None, style: str = "") -> QPushButton:
    widget = QPushButton()
    widget.setObjectName(style)
    bind(widget, lambda: widget.setText(tr(key)))
    if on_click:
        widget.clicked.connect(lambda: on_click())
    return widget


def icon_button(
    glyph: str, tip: str, on_click: Callable[[], Any] | None = None, text: str = ""
) -> QPushButton:
    """图标按钮。tip 同时是悬停提示和读屏软件读出的名称。"""
    widget = QPushButton()
    widget.setObjectName("icon")

    def refresh() -> None:
        widget.setIcon(theme.glyph_icon(glyph, theme.colors.label))
        widget.setToolTip(tr(tip))
        widget.setAccessibleName(tr(tip))
        if text:
            widget.setText(f" {tr(text)}")

    bind(widget, refresh)
    if on_click:
        widget.clicked.connect(lambda: on_click())
    return widget


def checkbox(key: str, checked: bool = False) -> QCheckBox:
    widget = QCheckBox()
    widget.setChecked(checked)
    bind(widget, lambda: widget.setText(tr(key)))
    return widget


def line_edit(text: str = "", placeholder: str = "") -> QLineEdit:
    widget = QLineEdit(text)
    if placeholder:
        bind(widget, lambda: widget.setPlaceholderText(tr(placeholder)))
    return widget


class Combo(QComboBox):
    """忽略滚轮：滚动页面时不会误改选项。"""

    changed = Signal()

    def __init__(self, options: Options, value: Any = None) -> None:
        super().__init__()
        self._options = options
        self.addItems([""] * len(options))
        bind(self, self._refresh)
        if value is not None:
            self.set_value(value)
        self.currentIndexChanged.connect(self.changed)

    def _refresh(self) -> None:
        for index, (text, _) in enumerate(self._options):
            self.setItemText(index, str(text))

    def value(self) -> Any:
        return self._options[self.currentIndex()][1]

    def set_value(self, value: Any) -> None:
        self.setCurrentIndex([option for _, option in self._options].index(value))

    def wheelEvent(self, event) -> None:
        event.ignore()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        _paint_chevron(self)


def _paint_chevron(widget: QWidget) -> None:
    state = QStyle.StateFlag.State_Enabled if widget.isEnabled() else QStyle.StateFlag.State_None
    area = QRectF(widget.width() - 26, 0, 18, widget.height())
    theme.draw_chevron(QPainter(widget), area, state)


class MenuButton(QPushButton):
    """点开后出现菜单的按钮，右侧带下拉箭头。"""

    def __init__(self, key: str) -> None:
        super().__init__()
        self.setObjectName("menu")
        bind(self, lambda: self.setText(tr(key)))

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        _paint_chevron(self)


class Spin(QSpinBox):
    def __init__(self, low: int, high: int, value: int) -> None:
        super().__init__()
        self.setRange(low, high)
        self.setValue(value)
        self.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)

    def wheelEvent(self, event) -> None:
        event.ignore()


class Segments(QFrame):
    """分段控件：选项少、需要一眼看全时代替下拉框。"""

    changed = Signal()

    def __init__(self, options: Options, value: Any = None, tips: Sequence[str] = ()) -> None:
        super().__init__()
        self.setObjectName("segments")
        self._values = [option for _, option in options]
        self.group = QButtonGroup(self)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(1, 1, 1, 1)
        layout.setSpacing(0)
        for index, (text, _) in enumerate(options):
            segment = QPushButton()
            segment.setCheckable(True)
            bind(segment, lambda s=segment, text=text: self._set_text(s, str(text)))
            if tips:
                bind(segment, lambda s=segment, tip=tips[index]: s.setToolTip(tr(tip)))
            self.group.addButton(segment, index)
            layout.addWidget(segment, 1)
        self.set_value(self._values[0] if value is None else value)
        self.group.idToggled.connect(lambda _, on: on and self.changed.emit())
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    @staticmethod
    def _set_text(segment: QPushButton, text: str) -> None:
        segment.setText(text)
        # 选中后字体变粗，按粗体预留宽度，避免文字被裁或整排跳动
        font = QFont(segment.font())
        font.setWeight(QFont.Weight.DemiBold)
        segment.setMinimumWidth(QFontMetrics(font).horizontalAdvance(text) + 38)

    def value(self) -> Any:
        return self._values[self.group.checkedId()]

    def set_value(self, value: Any) -> None:
        self.group.button(self._values.index(value)).setChecked(True)


def read(widget: QWidget) -> Any:
    if isinstance(widget, QLineEdit):
        return widget.text()
    if isinstance(widget, QCheckBox):
        return widget.isChecked()
    return widget.value()


def on_change(widget: QWidget, slot: Callable[[], None]) -> None:
    if isinstance(widget, QLineEdit):
        widget.textChanged.connect(lambda: slot())
    elif isinstance(widget, QCheckBox):
        widget.toggled.connect(lambda: slot())
    elif isinstance(widget, QSpinBox):
        widget.valueChanged.connect(lambda: slot())
    else:
        widget.changed.connect(slot)


def field(key: str, widget: QWidget) -> QVBoxLayout:
    """小标题在上、控件在下的一个字段。"""
    caption = label(key, "caption")
    caption.setBuddy(widget)
    bind(widget, lambda: widget.setAccessibleName(tr(key)))
    widget.setFixedHeight(widget.fontMetrics().height() + 17)
    layout = QVBoxLayout()
    layout.setSpacing(4)
    layout.addWidget(caption)
    layout.addWidget(widget)
    return layout


class Bar(QFrame):
    """列表上方的一条消息，不打断操作。最多带两个动作。"""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("bar")
        self.symbol = QLabel()
        self.title = QLabel()
        self.title.setObjectName("strong")
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.actions = [QPushButton(), QPushButton()]
        self._callbacks: list[Callable[[], None] | None] = [None, None]
        self.close_button = icon_button("close", "button.close", self.dismiss)
        texts = QVBoxLayout()
        texts.setSpacing(1)
        texts.addWidget(self.title)
        texts.addWidget(self.text)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 8, 8)
        layout.setSpacing(10)
        layout.addWidget(self.symbol)
        layout.addLayout(texts, 1)
        for index, action in enumerate(self.actions):
            action.clicked.connect(lambda _=False, i=index: self._run(i))
            layout.addWidget(action)
        layout.addWidget(self.close_button)
        self._content: tuple | None = None
        self.on_dismiss: Callable[[], None] | None = None
        self.hide()
        bind(self, self._refresh)

    def show_message(
        self,
        kind: str,
        title: Text | str,
        text: Text | str | Sequence[Text] = "",
        *actions: tuple[Text, Callable[[], None]],
    ) -> None:
        self._content = (kind, title, text, actions)
        self._refresh()
        self.show()

    def _refresh(self) -> None:
        if self._content is None:
            return
        kind, title, text, actions = self._content
        self.setProperty("kind", kind)
        self.style().unpolish(self)
        self.style().polish(self)
        glyph, color = {
            "good": ("good", theme.colors.good),
            "warn": ("warn", theme.colors.warn),
            "info": ("good", theme.colors.accent_text),
        }[kind]
        self.symbol.setPixmap(theme.glyph_icon(glyph, color, 18).pixmap(18, 18))
        self.title.setText(str(title))
        body = str(text) if isinstance(text, Text | str) else " ".join(map(str, text))
        self.text.setText(body)
        self.text.setVisible(bool(body))
        for index, widget in enumerate(self.actions):
            used = index < len(actions)
            widget.setVisible(used)
            if used:
                widget.setText(str(actions[index][0]))
                self._callbacks[index] = actions[index][1]

    def _run(self, index: int) -> None:
        if callback := self._callbacks[index]:
            callback()

    def clear(self) -> None:
        self._content = None
        self.hide()

    def dismiss(self) -> None:
        self.clear()
        if self.on_dismiss:
            self.on_dismiss()


class DropFrame(QWidget):
    """空状态：虚线框提示可以拖放。"""

    def __init__(self) -> None:
        super().__init__()
        self.active = False

    def set_active(self, active: bool) -> None:
        self.active = active
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(self.rect()).adjusted(18, 18, -18, -18)
        pen = QPen(QColor(theme.colors.accent if self.active else theme.colors.outline), 1.5)
        pen.setDashPattern([5, 4])
        painter.setPen(pen)
        if self.active:
            painter.setBrush(QColor(theme.colors.accent_tint))
        painter.drawRoundedRect(area, 14, 14)


class ProblemLabel(QWidget):
    """警告图标加一句话；没有内容时隐藏。"""

    def __init__(self) -> None:
        super().__init__()
        symbol = QLabel()
        bind(
            symbol,
            lambda: symbol.setPixmap(
                theme.glyph_icon("warn", theme.colors.warn, 15).pixmap(15, 15)
            ),
        )
        self.label = QLabel()
        self.label.setObjectName("warning")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        layout.addWidget(symbol)
        layout.addWidget(self.label)
        layout.addStretch(1)

    def set_text(self, text: str) -> None:
        self.label.setText(text)
        self.setVisible(bool(text))

    def text(self) -> str:
        return self.label.text()


def glyph_label(name: str, size: int) -> QLabel:
    widget = QLabel()
    widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
    bind(
        widget,
        lambda: widget.setPixmap(
            theme.glyph_icon(name, theme.colors.accent, size).pixmap(QSize(size, size))
        ),
    )
    return widget
