"""进阶模式的规则面板：每条规则一张卡片，可启用、编辑、调整顺序和删除。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QMenu,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..core.rules import (
    RULE_TYPES,
    AddDate,
    AddNumber,
    AddText,
    ChangeCase,
    RemoveChars,
    ReplaceText,
    Rule,
    SetName,
    presets,
)
from ..i18n import Text, t, tr
from .fields import CASES, POSITIONS, SCOPES, SOURCES, date_formats
from .theme import bind
from .widgets import (
    Combo,
    MenuButton,
    Segments,
    Spin,
    checkbox,
    icon_button,
    label,
    line_edit,
    on_change,
    read,
)


def _fields(rule: Rule) -> list[tuple[str, str, QWidget]]:
    """(规则属性名, 标签, 输入控件)。标签为空的是自带文字的复选框。"""
    match rule:
        case SetName():
            return [("text", "field.name", line_edit(rule.text, "field.name_example"))]
        case AddText():
            return [
                ("text", "field.text", line_edit(rule.text)),
                ("position", "field.position", Segments(POSITIONS, rule.position)),
            ]
        case RemoveChars():
            return [
                ("count", "field.count", Spin(0, 255, rule.count)),
                ("position", "field.position", Segments(POSITIONS, rule.position)),
            ]
        case ReplaceText():
            return [
                ("find", "field.find", line_edit(rule.find)),
                (
                    "replacement",
                    "field.replacement",
                    line_edit(rule.replacement, "field.replacement_empty"),
                ),
                ("match_case", "", checkbox("field.match_case", rule.match_case)),
            ]
        case AddNumber():
            return [
                ("start", "field.first_number", Spin(0, 99_999_999, rule.start)),
                ("digits", "field.digits", Spin(1, 10, rule.digits)),
                ("separator", "field.separator", line_edit(rule.separator)),
                ("position", "field.position", Segments(POSITIONS, rule.position)),
                (
                    "restart_per_folder",
                    "",
                    checkbox("field.restart", rule.restart_per_folder),
                ),
            ]
        case ChangeCase():
            return [("style", "field.style", Combo(CASES, rule.style))]
        case AddDate():
            return [
                ("source", "field.date_source", Combo(SOURCES, rule.source)),
                ("format", "field.date_format", Combo(date_formats(), rule.format)),
                ("separator", "field.separator", line_edit(rule.separator)),
                ("position", "field.position", Segments(POSITIONS, rule.position)),
            ]
    raise TypeError(rule)


def _space_note(rule: Rule) -> Text | None:
    """输入框里的空格看不见，用文字说明。"""
    if isinstance(rule, ReplaceText) and rule.find and not rule.find.strip(" "):
        return t("hint.spaces", n=len(rule.find))
    return None


class RuleCard(QFrame):
    changed = Signal()
    move_requested = Signal(int)
    remove_requested = Signal()

    def __init__(self, rule: Rule) -> None:
        super().__init__()
        self.setObjectName("rule")
        self._rule = rule
        self._index = 0
        self.enabled = checkbox("rules.title", rule.enabled)
        self.enabled.setObjectName("strong")
        self.up = icon_button("up", "rules.up", lambda: self.move_requested.emit(-1))
        self.down = icon_button("down", "rules.down", lambda: self.move_requested.emit(1))
        self.remove = icon_button("remove", "rules.remove", self.remove_requested.emit)

        header = QHBoxLayout()
        header.setSpacing(0)
        header.addWidget(self.enabled, 1)
        for widget in (self.up, self.down, self.remove):
            header.addWidget(widget)

        self.inputs: dict[str, QWidget] = {}
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(7)
        scope = Combo(SCOPES, rule.scope)
        for name, key, widget in [*_fields(rule), ("scope", "field.scope", scope)]:
            self.inputs[name] = widget
            if key:
                caption = label(key, "muted")
                caption.setBuddy(widget)
                form.addRow(caption, widget)
                bind(widget, lambda w=widget, k=key: w.setAccessibleName(tr(k)))
            else:
                form.addRow(widget)
            on_change(widget, self._on_change)

        self.hint = label(style="hint", wrap=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 8, 12)
        layout.addLayout(header)
        layout.addLayout(form)
        layout.addWidget(self.hint)
        self.enabled.toggled.connect(self._on_change)
        bind(self, self._refresh)

    def rule(self) -> Rule:
        values = {name: read(widget) for name, widget in self.inputs.items()}
        return replace(self._rule, enabled=self.enabled.isChecked(), **values)

    def set_position(self, index: int, total: int) -> None:
        self._index = index
        self.up.setEnabled(index > 0)
        self.down.setEnabled(index < total - 1)
        self._refresh()

    def _on_change(self) -> None:
        self._refresh()
        self.changed.emit()

    def _refresh(self) -> None:
        self.enabled.setText(f"{self._index + 1}. {self._rule.title}")
        rule = self.rule()
        hint = (rule.hint() or _space_note(rule)) if rule.enabled else t("hint.disabled")
        self.hint.setText(str(hint or ""))
        self.hint.setVisible(hint is not None)


class RulePanel(QFrame):
    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("card")
        self.cards: list[RuleCard] = []

        self.clear_button = icon_button("remove", "rules.clear", self.clear)
        header = QHBoxLayout()
        header.addWidget(label("rules.title", "title"), 1)
        header.addWidget(self.clear_button)

        self.add_button = MenuButton("rules.add")
        self.preset_button = MenuButton("rules.presets")
        self._add_menu(
            self.add_button, lambda: [(kind.title, kind) for kind in RULE_TYPES], lambda k: k()
        )
        self._add_menu(self.preset_button, presets, lambda rule: rule)
        buttons = QHBoxLayout()
        buttons.addWidget(self.add_button, 1)
        buttons.addWidget(self.preset_button, 1)

        self.empty = label("rules.empty", "muted", wrap=True)
        body = QWidget()
        body.setObjectName("ruleList")
        self._list = QVBoxLayout(body)
        self._list.setContentsMargins(0, 0, 6, 0)
        self._list.setSpacing(10)
        self._list.addWidget(self.empty)
        self._list.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setObjectName("scroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().setObjectName("ruleList")
        self.scroll.setWidget(body)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 10, 12)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addLayout(buttons)
        layout.addWidget(self.scroll, 1)
        self._renumber()

    def _add_menu(self, owner: QPushButton, options, build) -> None:
        menu = QMenu(owner)

        def fill() -> None:
            menu.clear()
            for title, option in options():
                menu.addAction(str(title), lambda o=option: self.add_rules([build(o)]))

        bind(menu, fill)
        owner.setMenu(menu)

    def rules(self) -> list[Rule]:
        return [card.rule() for card in self.cards]

    def add_rules(self, rules: Sequence[Rule]) -> None:
        for rule in rules:
            card = RuleCard(rule)
            card.changed.connect(self.changed)
            card.move_requested.connect(lambda step, card=card: self._move(card, step))
            card.remove_requested.connect(lambda card=card: self._remove(card))
            self.cards.append(card)
            self._list.insertWidget(self._list.count() - 1, card)
        self._renumber()
        self.changed.emit()

    def clear(self) -> None:
        for card in self.cards:
            self._discard(card)
        self.cards.clear()
        self._renumber()
        self.changed.emit()

    def disable_all(self) -> None:
        """规则留着但先停用，否则继续处理时会在新名称上再改一遍。"""
        self.blockSignals(True)
        for card in self.cards:
            card.enabled.setChecked(False)
        self.blockSignals(False)

    def _move(self, card: RuleCard, step: int) -> None:
        index = self.cards.index(card)
        target = index + step
        if not 0 <= target < len(self.cards):
            return
        self.cards.insert(target, self.cards.pop(index))
        self._list.removeWidget(card)
        self._list.insertWidget(target + 1, card)  # 第 0 个是空状态说明
        self._renumber()
        self.changed.emit()

    def _remove(self, card: RuleCard) -> None:
        self.cards.remove(card)
        self._discard(card)
        self._renumber()
        self.changed.emit()

    def _discard(self, card: RuleCard) -> None:
        self._list.removeWidget(card)
        card.hide()
        card.deleteLater()

    def _renumber(self) -> None:
        for index, card in enumerate(self.cards):
            card.set_position(index, len(self.cards))
        self.empty.setVisible(not self.cards)
        self.clear_button.setVisible(bool(self.cards))
