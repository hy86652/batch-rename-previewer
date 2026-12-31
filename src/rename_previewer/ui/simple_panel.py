"""简单模式：选一件事，填一两个框。内部仍然转换成同样的规则。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.rules import (
    AddDate,
    AddNumber,
    AddText,
    ChangeCase,
    Position,
    RemoveBrackets,
    RemoveChars,
    ReplaceText,
    Rule,
    SetName,
)
from ..core.scanner import SortMode
from ..i18n import t, tr
from .fields import CASES, POSITIONS, REMOVALS, SORTS, SOURCES, date_formats
from .theme import bind
from .widgets import Combo, Segments, Spin, field, line_edit, on_change, read

TASKS = ("name", "text", "replace", "remove", "number", "date", "case")


class SimplePanel(QFrame):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        self.inputs: dict[str, dict[str, QWidget]] = {
            "name": {
                "name": line_edit(placeholder="field.name_example"),
                "first_number": Spin(0, 99_999_999, 1),
                "order": Combo(SORTS),
            },
            "text": {
                "text": line_edit(placeholder="field.text_example"),
                "position": Segments(POSITIONS),
            },
            "replace": {
                "find": line_edit(),
                "replacement": line_edit(placeholder="field.replacement_empty"),
            },
            "remove": {
                "removal": Combo(REMOVALS),
                "removed_text": line_edit(placeholder="field.removed_example"),
                "count": Spin(1, 255, 1),
            },
            "number": {
                "position": Segments(POSITIONS),
                "first_number": Spin(0, 99_999_999, 1),
                "order": Combo(SORTS),
            },
            "date": {
                "date_source": Combo(SOURCES),
                "date_format": Combo(date_formats()),
                "position": Segments(POSITIONS),
            },
            "case": {"style": Combo(CASES)},
        }
        self.tasks = Segments([(t(f"task.{task}"), task) for task in TASKS])
        bind(self.tasks, lambda: self.tasks.setAccessibleName(tr("task.label")))
        self._boxes: dict[QWidget, QWidget] = {}  # 控件 → 连同小标题的整块
        self.pages = QStackedWidget()
        for task in TASKS:
            self.pages.addWidget(self._build_page(self.inputs[task]))
        self.pages.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(12)
        layout.addWidget(self.tasks, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self.pages)
        self.tasks.changed.connect(self._task_changed)
        self.inputs["remove"]["removal"].changed.connect(self._removal_changed)
        self._removal_changed()

    def _build_page(self, inputs: dict[str, QWidget]) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)
        for name, widget in inputs.items():
            text = isinstance(widget, QLineEdit)
            if isinstance(widget, Spin):
                widget.setFixedWidth(90)
            elif isinstance(widget, Combo):
                widget.setMinimumWidth(170)
            box = QWidget()
            box.setLayout(field(f"field.{name}", widget))
            box.layout().setContentsMargins(0, 0, 0, 0)
            self._boxes[widget] = box
            layout.addWidget(box, 1 if text else 0)
            on_change(widget, self.changed.emit)
        layout.addStretch(0)  # 没有文字框时把控件推到左边
        return page

    def _removal_changed(self) -> None:
        """只显示用得上的那个输入框。"""
        inputs = self.inputs["remove"]
        removal = inputs["removal"].value()
        self._boxes[inputs["removed_text"]].setVisible(removal == "text")
        self._boxes[inputs["count"]].setVisible(removal in ("start", "end"))
        self.focus_first()

    def _task_changed(self) -> None:
        self.pages.setCurrentIndex(TASKS.index(self.tasks.value()))
        self.focus_first()
        self.changed.emit()

    def focus_first(self) -> None:
        """选好要做什么之后就能直接打字。"""
        for widget in self.inputs[self.tasks.value()].values():
            if isinstance(widget, QLineEdit) and widget.isVisible():
                widget.setFocus()
                return

    def _values(self) -> dict:
        return {name: read(widget) for name, widget in self.inputs[self.tasks.value()].items()}

    def rules(self, count: int = 1) -> list[Rule]:
        """当前这件事对应的规则；还没填好时返回空列表。count 是参与编号的文件数。"""
        v = self._values()
        digits = max(2, len(str(v.get("first_number", 0) + max(count, 1) - 1)))
        match self.tasks.value():
            case "name" if v["name"]:
                rules: list[Rule] = [SetName(text=v["name"])]
                if count != 1:  # 只有一个文件时不需要编号
                    rules.append(
                        AddNumber(
                            start=v["first_number"],
                            digits=digits,
                            separator=" ",
                            position=Position.END,
                        )
                    )
                return rules
            case "text" if v["text"]:
                return [AddText(text=v["text"], position=v["position"])]
            case "replace" if v["find"]:
                return [ReplaceText(find=v["find"], replacement=v["replacement"])]
            case "remove":
                match v["removal"]:
                    case "text" if v["removed_text"]:
                        return [ReplaceText(find=v["removed_text"])]
                    case "start" | "end":
                        return [RemoveChars(count=v["count"], position=Position(v["removal"]))]
                    case "brackets":
                        return [RemoveBrackets()]
            case "number":
                return [AddNumber(start=v["first_number"], digits=digits, position=v["position"])]
            case "date":
                return [
                    AddDate(
                        source=v["date_source"], format=v["date_format"], position=v["position"]
                    )
                ]
            case "case":
                return [ChangeCase(style=v["style"])]
        return []

    def sort(self) -> SortMode:
        return self._values().get("order", SortMode.NAME)

    def clear_text(self) -> None:
        """改名成功后清空输入，避免同样的文字被再加一次。"""
        self._silently(self._clear_edits)

    def reset(self) -> None:
        """回到第一件事，准备开始新的一轮。"""
        self._silently(self._reset)

    def _silently(self, action) -> None:
        self.blockSignals(True)
        action()
        self.blockSignals(False)

    def _clear_edits(self) -> None:
        for inputs in self.inputs.values():
            for widget in inputs.values():
                if isinstance(widget, QLineEdit):
                    widget.clear()

    def _reset(self) -> None:
        self._clear_edits()
        self.tasks.set_value(TASKS[0])
