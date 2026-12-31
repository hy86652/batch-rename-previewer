"""预览与结果共用的列表。新名称中改动的部分会高亮，一眼就能看出变了什么。"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Sequence
from difflib import SequenceMatcher
from functools import lru_cache

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QPointF,
    QRect,
    QRectF,
    Qt,
    Signal,
)
from PySide6.QtGui import QAction, QColor, QPainter, QTextCharFormat, QTextLayout
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QLineEdit,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTableView,
)

from ..core.executor import Outcome, ResultItem
from ..core.names import split_name, utf16_length
from ..core.planner import PlanItem, Status
from ..i18n import t, tr
from . import theme
from .theme import bind

Item = PlanItem | ResultItem

PROBLEMS = {Status.BLOCKED, Outcome.FAILED}
CHANGED = {Status.READY, Outcome.SUCCESS}
# 状态总是同时用符号、文字和颜色表达；(图标, 颜色名)
STATUS_LOOK = {
    Status.READY: ("", "label2"),
    Status.UNCHANGED: ("", "label2"),
    Status.EXCLUDED: ("", "label2"),
    Status.BLOCKED: ("warn", "bad"),
    Outcome.SUCCESS: ("good", "good"),
    Outcome.SKIPPED: ("", "label2"),
    Outcome.FAILED: ("bad", "bad"),
}
PREVIEW_HEADERS = ("column.old", "column.new", "column.folder", "column.status")
UNDO_HEADERS = ("column.now", "column.restored", "column.folder", "column.status")
OLD, NEW, FOLDER, STATUS = range(4)
CHECK_WIDTH = 30
EDIT_WIDTH = 22


def status_of(item: Item) -> Status | Outcome:
    return item.status if isinstance(item, PlanItem) else item.outcome


def status_text(item: Item) -> str:
    status = status_of(item)
    manual = isinstance(item, PlanItem) and item.manual and status == Status.READY
    text = tr("status.manual" if manual else f"status.{status.value}")
    if item.message and status not in (Status.UNCHANGED, Status.EXCLUDED):
        if status == Status.BLOCKED:
            return first_sentence(str(item.message))
        return str(t("status.with_reason", status=text, reason=first_sentence(str(item.message))))
    return text


def csv_row(item: Item) -> tuple[str, str, str, str, str]:
    status = tr(f"status.{status_of(item).value}")
    return item.old_name, item.new_name, item.folder, status, str(item.message)


@lru_cache(maxsize=2048)
def changed_ranges(old: str, new: str) -> tuple[tuple[int, int], ...]:
    """新名称中与旧名称不同的片段：[(起点, 终点)]。

    主名和扩展名分开比较。主名大半都变了时整段标出，零碎的相同字符没有意义。
    """
    old_stem, old_ext = split_name(old)
    new_stem, new_ext = split_name(new)
    matcher = SequenceMatcher(None, old_stem, new_stem, autojunk=False)
    same = sum(block.size for block in matcher.get_matching_blocks())
    contained = old_stem in new_stem or new_stem in old_stem
    if not contained and same < 0.6 * max(len(old_stem), len(new_stem)):
        ranges = [(0, len(new_stem))]
    else:
        ranges = [(b1, b2) for tag, _, _, b1, b2 in matcher.get_opcodes() if tag != "equal"]
    if old_ext != new_ext:
        ranges.append((len(new_stem), len(new)))
    return tuple((start, end) for start, end in ranges if end > start)


@lru_cache(maxsize=2048)
def removed_ranges(old: str, new: str) -> tuple[tuple[int, int], ...]:
    """只删不加时，旧名称中被删掉的片段；这种改动在新名称里看不出来。"""
    old_stem, old_ext = split_name(old)
    new_stem, new_ext = split_name(new)
    matcher = SequenceMatcher(None, old_stem, new_stem, autojunk=False)
    changes = [code for code in matcher.get_opcodes() if code[0] != "equal"]
    if old_ext != new_ext or any(tag != "delete" for tag, *_ in changes):
        return ()
    return tuple((a1, a2) for _, a1, a2, _, _ in changes)


def first_sentence(text: str) -> str:
    """列表里只放得下原因；怎么解决写在下方的完整说明中。"""
    return re.split(r"。|\. ", text, maxsplit=1)[0].rstrip(".")


class ItemModel(QAbstractTableModel):
    check_changed = Signal(object, bool)
    name_edited = Signal(object, str)  # (文件, 输入的新名称)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.items: Sequence[Item] = ()
        self.headers = PREVIEW_HEADERS
        self.checkable = False
        self.idle = False  # 还没有设置任何规则：不显示一整列“无变化”
        self.root = ""
        self.only_problems = False
        self._rows: Sequence[int] = ()

    def show(
        self,
        items: Sequence[Item],
        root: str = "",
        headers: tuple[str, ...] = PREVIEW_HEADERS,
        checkable: bool = False,
        idle: bool = False,
    ) -> None:
        self.beginResetModel()
        self.items, self.root, self.idle = items, root, idle
        self.headers, self.checkable = headers, checkable
        self._update_rows()
        self.endResetModel()

    def set_only_problems(self, only: bool) -> None:
        self.beginResetModel()
        self.only_problems = only
        self._update_rows()
        self.endResetModel()

    def _update_rows(self) -> None:
        self._rows = [
            i
            for i, item in enumerate(self.items)
            if not self.only_problems or status_of(item) in PROBLEMS
        ]

    def item(self, row: int) -> Item:
        return self.items[self._rows[row]]

    def row_of(self, key: tuple[str, str]) -> int | None:
        rows = range(len(self._rows))
        return next((r for r in rows if (self.item(r).folder, self.item(r).old_name) == key), None)

    def editable(self, index) -> bool:
        return (
            self.checkable
            and index.column() == NEW
            and status_of(self.item(index.row())) != Status.EXCLUDED
        )

    def rowCount(self, parent=QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.headers)

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal:
            return None
        if role == Qt.ItemDataRole.DisplayRole:
            return tr(self.headers[section])
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        return None

    def _folder_text(self, folder: str) -> str:
        if not self.root or not (folder + os.sep).startswith(self.root.rstrip(os.sep) + os.sep):
            return folder
        if folder == self.root:
            return os.path.basename(folder) or folder
        return os.path.relpath(folder, os.path.dirname(self.root))

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        item = self.item(index.row())
        column = index.column()
        if role in (Qt.ItemDataRole.DisplayRole, Qt.ItemDataRole.ToolTipRole):
            if column == OLD:
                return item.old_name
            if column == NEW:
                if role == Qt.ItemDataRole.ToolTipRole and self.editable(index):
                    return f"{item.new_name}\n{tr('table.edit_tip')}"
                return item.new_name
            if column == FOLDER:
                full = role == Qt.ItemDataRole.ToolTipRole
                return item.folder if full else self._folder_text(item.folder)
            if self.idle and status_of(item) == Status.UNCHANGED:
                return ""
            return status_text(item)
        if role == Qt.ItemDataRole.CheckStateRole and column == OLD and self.checkable:
            checked = status_of(item) != Status.EXCLUDED
            return Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
        return None

    def flags(self, index):
        flags = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if self.checkable and index.column() == OLD:
            flags |= Qt.ItemFlag.ItemIsUserCheckable
        if self.editable(index):
            flags |= Qt.ItemFlag.ItemIsEditable
        return flags

    def setData(self, index, value, role=Qt.ItemDataRole.EditRole) -> bool:
        if role == Qt.ItemDataRole.EditRole and self.editable(index):
            self.name_edited.emit(self.item(index.row()), value)
            return True
        if role != Qt.ItemDataRole.CheckStateRole or not self.checkable:
            return False
        self.check_changed.emit(
            self.item(index.row()), Qt.CheckState(value) == Qt.CheckState.Checked
        )
        return True


class ItemDelegate(QStyledItemDelegate):
    """整行选中底色、细分隔线、状态图标，以及新名称中的高亮和修改。"""

    edit_requested = Signal(int)
    advanced = Signal(int, int)  # 编辑时按 Tab：(当前行, 往下或往上)

    def createEditor(self, parent, option, index) -> QLineEdit:
        editor = QLineEdit(parent)
        editor.setAccessibleName(tr("column.new"))
        editor.setProperty("row", index.row())
        return editor

    def setEditorData(self, editor, index) -> None:
        editor.setText(index.data())

    def setModelData(self, editor, model, index) -> None:
        model.setData(index, editor.text(), Qt.ItemDataRole.EditRole)

    def updateEditorGeometry(self, editor, option, index) -> None:
        editor.setGeometry(option.rect.adjusted(-2, 1, -2, -2))

    def eventFilter(self, editor, event) -> bool:
        tabs = {Qt.Key.Key_Tab: 1, Qt.Key.Key_Backtab: -1}
        if event.type() == event.Type.KeyPress and event.key() in tabs:
            row = editor.property("row")
            self.commitData.emit(editor)
            self.closeEditor.emit(editor, self.EndEditHint.NoHint)
            self.advanced.emit(row, tabs[event.key()])
            return True
        return super().eventFilter(editor, event)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        colors = theme.colors
        model: ItemModel = index.model()
        item = model.item(index.row())
        status = status_of(item)
        column = index.column()
        rect = option.rect
        painter.save()
        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(rect, QColor(colors.selection))
        painter.setPen(QColor(colors.line))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        if option.state & QStyle.StateFlag.State_HasFocus and option.widget.hasFocus():
            painter.fillRect(QRect(rect.left(), rect.top() + 6, 3, rect.height() - 12),
                             QColor(colors.accent))  # fmt: skip

        area = QRectF(rect).adjusted(8, 0, -8, 0)
        if column == OLD and model.checkable:
            checked = status != Status.EXCLUDED
            state = QStyle.StateFlag.State_Enabled
            state |= QStyle.StateFlag.State_On if checked else QStyle.StateFlag.State_Off
            theme.draw_checkbox(painter, QRectF(area.left(), area.top(), 18, area.height()), state)
            area.setLeft(area.left() + CHECK_WIDTH)

        text = index.data() or ""
        color = colors.label
        ranges: tuple[tuple[int, int], ...] = ()
        if (column == OLD and status == Status.EXCLUDED) or column == FOLDER:
            color = colors.label2
        elif column == OLD and status in CHANGED:
            ranges = removed_ranges(item.old_name, item.new_name)
        elif column == NEW:
            if status in CHANGED:
                ranges = changed_ranges(item.old_name, item.new_name)
            else:
                color = colors.label2
            if model.editable(index):
                if option.state & QStyle.StateFlag.State_MouseOver:
                    painter.setFont(theme.glyph_font(14))
                    painter.setPen(QColor(colors.label2))
                    right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
                    painter.drawText(area, right, theme.GLYPHS["edit"])
                area.setRight(area.right() - EDIT_WIDTH)
        elif column == STATUS:
            glyph, name = STATUS_LOOK[status]
            if status == Status.READY and item.message:  # 扩展名会改变
                glyph, name = "warn", "warn"
            color = getattr(colors, name)
            if glyph:
                painter.setFont(theme.glyph_font(15))
                painter.setPen(QColor(color))
                painter.drawText(area, Qt.AlignmentFlag.AlignVCenter, theme.GLYPHS[glyph])
                area.setLeft(area.left() + 23)
        self._draw_text(painter, option, area, text, color, ranges, column)
        painter.restore()

    @staticmethod
    def _draw_text(painter, option, area, text, color, ranges, column) -> None:
        metrics = option.fontMetrics
        painter.setFont(option.font)
        painter.setPen(QColor(color))
        if not ranges or metrics.horizontalAdvance(text) > area.width():
            sentence = column == STATUS
            mode = Qt.TextElideMode.ElideRight if sentence else Qt.TextElideMode.ElideMiddle
            if ranges and column == NEW:  # 太长放不下时没法逐字高亮，整体用强调色
                painter.setPen(QColor(theme.colors.accent_text))
            painter.drawText(
                area,
                Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine,
                metrics.elidedText(text, mode, int(area.width()) - 4),
            )
            return
        highlight = QTextCharFormat()
        if column == OLD:
            highlight.setForeground(QColor(theme.colors.label2))
            highlight.setFontStrikeOut(True)
        else:
            highlight.setForeground(QColor(theme.colors.accent_text))
            highlight.setBackground(QColor(theme.colors.accent_tint))
        formats = []
        for start, end in ranges:
            part = QTextLayout.FormatRange()
            # Qt 按 UTF-16 计数，表情符号等占两个单位
            part.start = utf16_length(text[:start])
            part.length = utf16_length(text[start:end])
            part.format = highlight
            formats.append(part)
        layout = QTextLayout(text, option.font)
        layout.setFormats(formats)
        layout.beginLayout()
        line = layout.createLine()
        line.setLineWidth(area.width() + 1)
        layout.endLayout()
        # 与其他列的文字对齐到同一条基线
        baseline = area.top() + (area.height() - metrics.height()) / 2 + metrics.ascent()
        layout.draw(painter, QPointF(area.left(), round(baseline - line.ascent())))

    def editorEvent(self, event, model, option, index) -> bool:
        """点击复选框附近即可切换，点击铅笔开始修改；空格键由基类处理。"""
        if event.type() == event.Type.MouseButtonRelease and index.column() == NEW:
            pencil = option.rect.right() - EDIT_WIDTH - 8
            if (
                model.editable(index)
                and event.button() == Qt.MouseButton.LeftButton
                and not event.modifiers()
                and event.position().x() > pencil
            ):
                self.edit_requested.emit(index.row())
                return True
            return False
        if event.type() == event.Type.MouseButtonRelease and index.column() == OLD:
            if not model.checkable or event.button() != Qt.MouseButton.LeftButton:
                return False
            if event.position().x() > option.rect.left() + CHECK_WIDTH + 4:
                return False
            checked = index.data(Qt.ItemDataRole.CheckStateRole) == Qt.CheckState.Checked
            state = Qt.CheckState.Unchecked if checked else Qt.CheckState.Checked
            return model.setData(index, state.value, Qt.ItemDataRole.CheckStateRole)
        if event.type() == event.Type.MouseButtonDblClick:
            return False
        return super().editorEvent(event, model, option, index)


class CheckHeader(QHeaderView):
    """第一列标题前带一个“全部勾选”框。"""

    toggled = Signal(bool)

    def __init__(self, parent: QTableView) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setSectionsClickable(True)
        self.state: Qt.CheckState | None = None  # None 表示不显示

    def set_state(self, state: Qt.CheckState | None) -> None:
        self.state = state
        self.viewport().update()

    def paintSection(self, painter, rect, section) -> None:
        if section != OLD or self.state is None:
            super().paintSection(painter, rect, section)
            return
        painter.save()
        painter.setPen(QColor(theme.colors.line))
        painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        flag = {
            Qt.CheckState.Checked: QStyle.StateFlag.State_On,
            Qt.CheckState.Unchecked: QStyle.StateFlag.State_Off,
            Qt.CheckState.PartiallyChecked: QStyle.StateFlag.State_NoChange,
        }[self.state]
        theme.draw_checkbox(
            painter,
            QRectF(rect.left() + 8, rect.top(), 18, rect.height()),
            flag | QStyle.StateFlag.State_Enabled,
        )
        font = painter.font()
        font.setPointSizeF(9)
        painter.setFont(font)
        painter.setPen(QColor(theme.colors.label2))
        painter.drawText(
            rect.adjusted(8 + CHECK_WIDTH, 0, 0, 0),
            Qt.AlignmentFlag.AlignVCenter,
            self.model().headerData(OLD, Qt.Orientation.Horizontal),
        )
        painter.restore()

    def mouseReleaseEvent(self, event) -> None:
        x = event.position().x()
        if (
            self.state is not None
            and x < CHECK_WIDTH + 4
            and self.cursor().shape() != (Qt.CursorShape.SplitHCursor)
        ):
            self.toggled.emit(self.state != Qt.CheckState.Checked)
        super().mouseReleaseEvent(event)


class ItemTable(QTableView):
    check_requested = Signal(object, bool)  # (涉及的文件, 是否勾选)
    reset_requested = Signal(object)  # 放弃这些文件的手动修改

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.items = ItemModel(self)
        self.setModel(self.items)
        delegate = ItemDelegate(self)
        self.setItemDelegate(delegate)
        delegate.edit_requested.connect(self.edit_name)
        delegate.advanced.connect(self._edit_neighbor)
        self._edit_next: tuple[str, str] | None = None
        # 什么时候开始修改由下面的方法决定
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.checks = CheckHeader(self)
        self.setHorizontalHeader(self.checks)
        self.checks.toggled.connect(lambda on: self.check_requested.emit(self.items.items, on))
        self.setShowGrid(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setWordWrap(False)
        self.setTabKeyNavigation(False)  # Tab 用来离开列表，方向键用来移动
        self.setMouseTracking(True)
        self.viewport().setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.verticalHeader().hide()
        self.verticalHeader().setDefaultSectionSize(36)
        header = self.horizontalHeader()
        header.setMinimumHeight(32)
        header.setStretchLastSection(True)
        header.setHighlightSections(False)
        header.sectionResized.connect(self._section_resized)
        self._user_resized = False
        self._fitting = False
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)
        self._edit_action = self._menu_action("table.edit", None)
        self._edit_action.setShortcut("F2")
        self._edit_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        self._edit_action.triggered.connect(lambda: self.edit_name(self.currentIndex().row()))
        self._reset_action = self._menu_action("table.reset", None)
        self._reset_action.triggered.connect(
            lambda: self.reset_requested.emit(self._selected_items())
        )
        separator = QAction(self)
        separator.setSeparator(True)
        self.addAction(separator)
        self._menu_action("table.check_all", lambda: (self.items.items, True))
        self._menu_action("table.check_none", lambda: (self.items.items, False))
        self._only_selected = self._menu_action("table.only_selected", None)
        self._only_selected.triggered.connect(self._keep_selected)

        # 由使用者放在列表下方，完整显示所选行的问题，长句子不会被截断
        self.detail = None
        self.selectionModel().currentChanged.connect(self._update_detail)
        self.selectionModel().selectionChanged.connect(self._update_menu)
        self.items.modelReset.connect(self._update_detail)
        bind(self, self._retranslate)

    def _menu_action(self, key: str, what: Callable[[], tuple] | None) -> QAction:
        action = QAction(self)
        bind(action, lambda: action.setText(tr(key)))
        if what:
            action.triggered.connect(lambda: self.check_requested.emit(*what()))
        self.addAction(action)
        return action

    def _selected_items(self) -> list[Item]:
        rows = sorted({index.row() for index in self.selectionModel().selectedRows()})
        return [self.items.item(row) for row in rows]

    def _keep_selected(self) -> None:
        if keep := self._selected_items():
            self.check_requested.emit(self.items.items, False)
            self.check_requested.emit(keep, True)

    # ---- 单独修改一个名称 ----

    def edit_name(self, row: int) -> None:
        index = self.items.index(row, NEW)
        if index.isValid() and self.items.editable(index):
            self.setCurrentIndex(index)
            self.edit(index)
            # 与资源管理器一样只选中主名，不会误删扩展名。Qt 打开输入框时会全选，所以放在之后
            stem = split_name(index.data())[0]
            self.indexWidget(index).setSelection(0, utf16_length(stem))

    def _edit_neighbor(self, row: int, step: int) -> None:
        """记住接下来改哪一个，等预览更新后再打开，否则刷新会把输入框关掉。"""
        if 0 <= row + step < self.items.rowCount():
            item = self.items.item(row + step)
            self._edit_next = item.folder, item.old_name

    def finish_editing(self) -> bool:
        """正在输入时先收下已输入的内容；返回是否真的在输入。"""
        editing = self.state() == QAbstractItemView.State.EditingState
        if editing:
            self.setFocus()  # 输入框失去焦点就会提交
        return editing

    def mouseDoubleClickEvent(self, event) -> None:
        super().mouseDoubleClickEvent(event)
        index = self.indexAt(event.position().toPoint())
        on_checkbox = index.column() == OLD and event.position().x() < CHECK_WIDTH + 8
        if event.button() == Qt.MouseButton.LeftButton and index.isValid() and not on_checkbox:
            self.edit_name(index.row())

    def _update_menu(self) -> None:
        for action in self.actions():
            action.setEnabled(self.items.checkable)
        row = self.currentIndex()
        self._edit_action.setEnabled(
            row.isValid() and self.items.editable(self.items.index(row.row(), NEW))
        )
        self._reset_action.setEnabled(
            self.items.checkable and any(item.manual for item in self._selected_items())
        )

    def _retranslate(self) -> None:
        self.setAccessibleName(tr("table.name"))
        self.viewport().update()
        self.horizontalHeader().viewport().update()
        self._update_detail()

    def show_items(self, items: Sequence[Item], **options) -> None:
        """替换内容，保持滚动位置和当前行。"""
        scroll = self.verticalScrollBar().value()
        current = self.currentIndex()
        self.items.show(items, **options)
        self.setCurrentIndex(self.items.index(current.row(), current.column()))
        self.verticalScrollBar().setValue(scroll)
        self._update_menu()
        excluded = sum(status_of(item) == Status.EXCLUDED for item in items)
        if not self.items.checkable:
            self.checks.set_state(None)
        elif not excluded:
            self.checks.set_state(Qt.CheckState.Checked)
        elif excluded == len(items):
            self.checks.set_state(Qt.CheckState.Unchecked)
        else:
            self.checks.set_state(Qt.CheckState.PartiallyChecked)
        key, self._edit_next = self._edit_next, None
        if key and (row := self.items.row_of(key)) is not None:
            self.edit_name(row)

    def show_folders(self, visible: bool) -> None:
        if self.isColumnHidden(FOLDER) == visible:
            self._fitting = True
            self.setColumnHidden(FOLDER, not visible)
            self._fitting = False
            self._fit()

    def _update_detail(self) -> None:
        if self.detail is None:
            return
        row = self.currentIndex()
        item = self.items.item(row.row()) if row.isValid() else None
        informative = (
            item is not None
            and item.message
            and status_of(item)
            not in (
                Status.UNCHANGED,
                Status.EXCLUDED,
            )
        )
        self.detail.setText(f"{item.old_name}\n{item.message}" if informative else "")
        self.detail.setVisible(bool(informative))

    def _section_resized(self, column: int) -> None:
        # 最后一列由表头自动拉伸，它的变化不代表用户拖动
        if not self._fitting and column != STATUS:
            self._user_resized = True

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _fit(self) -> None:
        """按比例分配列宽，让状态始终可见；用户自己拖过列宽后就不再调整。"""
        if self._user_resized:
            return
        self._fitting = True
        width = self.viewport().width()
        status = max(170, width * 3 // 10)
        shares = (
            ((OLD, 0.46), (NEW, 0.54))
            if self.isColumnHidden(FOLDER)
            else ((OLD, 0.37), (NEW, 0.42), (FOLDER, 0.21))
        )
        for column, share in shares:
            self.setColumnWidth(column, int((width - status) * share))
        self._fitting = False
