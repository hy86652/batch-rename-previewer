"""主窗口：拖入文件 → 说想怎么改 → 看着预览点改名。改完随时可以撤销。"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from enum import IntEnum
from pathlib import Path

from PySide6.QtCore import QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMenu,
    QProgressBar,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__, i18n
from ..core.errors import explain
from ..core.executor import (
    BatchResult,
    HistoryUnavailable,
    Outcome,
    build_undo_plan,
    dismiss,
    recover,
    run_plan,
    run_undo,
)
from ..core.export import write_csv
from ..core.history import HistoryStore, Record
from ..core.photo import taken_time
from ..core.planner import Plan, PlanItem, Status, build_plan, location_warning
from ..core.recipes import RecipeStore
from ..core.rules import needs_taken_time
from ..core.scanner import (
    FileEntry,
    FilterMode,
    ScanCancelled,
    ScanResult,
    scan,
    select_entries,
)
from ..i18n import Text, t, tr
from ..settings import Settings
from . import theme
from .dialogs import UndoDialog, ask, confirm_risks, tell
from .fields import SORTS
from .rule_panel import RulePanel
from .simple_panel import SimplePanel
from .table import PREVIEW_HEADERS, UNDO_HEADERS, ItemTable, csv_row
from .task import Task
from .theme import bind
from .widgets import (
    Bar,
    Combo,
    DropFrame,
    ProblemLabel,
    Segments,
    button,
    checkbox,
    glyph_label,
    icon_button,
    label,
)

REFRESH_DELAY_MS = 80
BUSY_DELAY_S = 0.3  # 很快就能读完时不闪现进度页


class Page(IntEnum):
    WELCOME = 0
    MESSAGE = 1
    BUSY = 2
    TABLE = 3


class MainWindow(QMainWindow):
    def __init__(self, store: HistoryStore, settings: Settings | None = None) -> None:
        super().__init__()
        self.store = store
        self.settings = settings or Settings(store.folder.parent / "settings.json")
        self.sources: list[str] = []
        self.scan: ScanResult | None = None
        self.plan = Plan()
        self.result: BatchResult | None = None
        self.excluded: set[tuple[str, str]] = set()
        self.manual: dict[tuple[str, str], str] = {}  # 用户亲手输入的新名称
        self._just_edited: tuple[str, str] | None = None
        self._taken: dict[tuple[str, str], datetime | None] = {}  # 已读过的拍摄时间
        self._scan_task: Task | None = None
        self._run_task: Task | None = None
        self._close_when_done = False
        self._undo_count = 0
        self._busy_text: Callable[[], str] = str
        self._message: tuple[Text, Text] | None = None
        self._refresh_timer = QTimer(self, singleShot=True, interval=REFRESH_DELAY_MS)
        self._refresh_timer.timeout.connect(self.refresh_preview)

        i18n.set_language(self.settings.language)
        self.resize(1080, 720)
        self.setMinimumSize(820, 560)
        self.setAcceptDrops(True)
        self._build()
        self.mode.set_value(self.settings.mode)
        self._show_mode()
        self._read_undo_state()
        bind(self, self._retranslate)
        self.files_button.setFocus()

    # ---- 搭建界面 ----

    def _build(self) -> None:
        root = QWidget()
        root.setObjectName("root")
        self.warning_bar = Bar()  # 文件夹本身需要注意的事
        self.message_bar = Bar()  # 结果和提示

        self.simple = SimplePanel()
        self.simple.changed.connect(self._inputs_changed)
        self.rules = RulePanel(RecipeStore(self.store.folder.parent / "recipes.json"))
        self.rules.setFixedWidth(340)
        self.rules.changed.connect(self._inputs_changed)
        self.rules.notice.connect(self.message_bar.show_message)

        self.filter_bar = self._build_filters()
        card = QFrame()
        card.setObjectName("card")
        inner = QVBoxLayout(card)
        inner.setContentsMargins(10, 8, 10, 10)
        inner.setSpacing(6)
        inner.addWidget(self.filter_bar)
        self.pages = QStackedWidget()
        for page in (
            self._build_welcome_page(),
            self._build_message_page(),
            self._build_busy_page(),
            self._build_table_page(),
        ):
            self.pages.addWidget(page)
        inner.addWidget(self.pages, 1)

        content = QVBoxLayout()
        content.setSpacing(12)
        for widget in (self.warning_bar, self.message_bar, self.simple):
            content.addWidget(widget)
        content.addWidget(card, 1)
        body = QHBoxLayout()
        body.setSpacing(12)
        body.addWidget(self.rules)
        body.addLayout(content, 1)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(18, 14, 18, 16)
        outer.setSpacing(12)
        outer.addLayout(self._build_header())
        outer.addLayout(body, 1)
        outer.addLayout(self._build_footer())
        self.setCentralWidget(root)

        for keys, action in (
            ("Ctrl+O", self.choose_files),
            ("Ctrl+Shift+O", self.choose_folder),
            ("F5", self.reload),
            ("Ctrl+Z", self.undo_latest),
            ("Ctrl+Return", self.rename),
            ("Ctrl+E", self.export_csv),
        ):
            QShortcut(QKeySequence(keys), self, action)

    def _build_header(self) -> QHBoxLayout:
        self.open_button = icon_button("open", "open.button", text="open.button")
        menu = QMenu(self.open_button)
        self._action(menu, "open.files", self.choose_files, "Ctrl+O")
        self._action(menu, "open.folder", self.choose_folder, "Ctrl+Shift+O")
        self.open_button.setMenu(menu)

        self.source_title = label(style="title")
        self.source_path = label(style="caption")
        titles = QVBoxLayout()
        titles.setSpacing(0)
        titles.addWidget(self.source_title)
        titles.addWidget(self.source_path)

        self.recursive = checkbox("source.subfolders")
        self.recursive.toggled.connect(self._recursive_changed)

        self.mode = Segments(
            ((t("mode.simple"), "simple"), (t("mode.advanced"), "advanced")),
            tips=("mode.simple_tip", "mode.advanced_tip"),
        )
        bind(self.mode, lambda: self.mode.setAccessibleName(tr("mode.label")))
        self.mode.changed.connect(self._mode_changed)

        self.undo_button = icon_button("undo", "undo.none", self.undo_latest, "undo.button")
        self.language_button = icon_button("globe", "language.tip")
        languages = QMenu(self.language_button)
        for code, name in i18n.LANGUAGES.items():
            languages.addAction(name, lambda code=code: self.set_language(code))
        self.language_button.setMenu(languages)

        self.more_button = icon_button("more", "more.tip")
        more = QMenu(self.more_button)
        self.reload_action = self._action(more, "more.reload", self.reload, "F5")
        self.export_action = self._action(more, "more.export_preview", self.export_csv, "Ctrl+E")
        more.addSeparator()
        self._action(more, "more.history", self.open_history_folder)
        self._action(more, "more.about", self.show_about)
        self._action(more, "more.about_qt", QApplication.aboutQt)
        self.more_button.setMenu(more)

        layout = QHBoxLayout()
        layout.setSpacing(8)
        layout.addWidget(self.open_button)
        layout.addSpacing(4)
        layout.addLayout(titles, 1)
        layout.addWidget(self.recursive)
        layout.addSpacing(8)
        layout.addWidget(self.mode)
        layout.addSpacing(8)
        layout.addWidget(self.undo_button)
        layout.addWidget(self.language_button)
        layout.addWidget(self.more_button)
        return layout

    @staticmethod
    def _action(menu: QMenu, key: str, slot: Callable[[], None], keys: str = ""):
        action = menu.addAction("", slot)

        def refresh() -> None:
            # 快捷键只作提示；真正的快捷键由窗口统一处理，避免重复触发
            action.setText(tr(key) + (f"\t{keys}" if keys else ""))

        bind(action, refresh)
        return action

    def _build_filters(self) -> QWidget:
        self.filter_mode = Combo(
            (
                (t("filter.all"), FilterMode.ALL),
                (t("filter.extension"), FilterMode.EXTENSION),
                (t("filter.keyword"), FilterMode.KEYWORD),
            )
        )
        bind(self.filter_mode, lambda: self.filter_mode.setAccessibleName(tr("filter.mode")))
        self.filter_text = QLineEdit()
        self.filter_text.setClearButtonEnabled(True)
        self.filter_text.hide()
        bind(self.filter_text, self._describe_filter)
        self.sort_mode = Combo(SORTS)
        bind(self.sort_mode, lambda: self.sort_mode.setAccessibleName(tr("sort.label")))
        self.hidden_files = checkbox("filter.hidden")

        self.filter_mode.changed.connect(self._filter_mode_changed)
        self.filter_text.textChanged.connect(self._inputs_changed)
        self.sort_mode.changed.connect(self._inputs_changed)
        self.hidden_files.toggled.connect(self._inputs_changed)

        bar = QWidget()
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(4, 4, 4, 2)
        layout.setSpacing(8)
        layout.addWidget(self.filter_mode)
        layout.addWidget(self.filter_text, 1)
        layout.addStretch(0)
        layout.addWidget(self.hidden_files)
        layout.addSpacing(6)
        layout.addWidget(self.sort_mode)
        return bar

    def _build_welcome_page(self) -> QWidget:
        self.drop_frame = DropFrame()
        title = label(style="hero")
        bind(
            title,
            lambda: title.setText(tr("empty.drop" if self.drop_frame.active else "empty.title")),
        )
        self.welcome_title = title
        self.files_button = button("open.files", self.choose_files, "primary")
        folder = button("open.folder", self.choose_folder)
        buttons = QHBoxLayout()
        buttons.setSpacing(10)
        buttons.addStretch(1)
        buttons.addWidget(self.files_button)
        buttons.addWidget(folder)
        buttons.addStretch(1)
        layout = QVBoxLayout(self.drop_frame)
        layout.setSpacing(8)
        layout.addStretch(1)
        layout.addWidget(glyph_label("drop", 44))
        layout.addSpacing(6)
        for widget in (title, label("empty.text", "muted")):
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(widget)
        layout.addSpacing(12)
        layout.addLayout(buttons)
        layout.addStretch(1)
        return self.drop_frame

    def _build_message_page(self) -> QWidget:
        page = QWidget()
        self.message_title = label(style="hero")
        self.message_text = label(style="muted", wrap=True)
        self.message_button = button("open.files")
        self._message_action: Callable[[], None] | None = None
        self._message_button_key = "open.files"
        self.message_button.clicked.connect(lambda: self._message_action and self._message_action())
        layout = QVBoxLayout(page)
        layout.setSpacing(8)
        layout.addStretch(1)
        for widget in (self.message_title, self.message_text):
            widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
            layout.addWidget(widget)
        layout.addSpacing(10)
        layout.addWidget(self.message_button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        return page

    def _build_busy_page(self) -> QWidget:
        page = QWidget()
        self.busy_label = label(style="title")
        self.busy_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.busy_bar = QProgressBar()
        self.busy_bar.setTextVisible(False)
        self.busy_bar.setFixedWidth(360)
        self.stop_button = button("busy.stop", self.stop_current)
        layout = QVBoxLayout(page)
        layout.setSpacing(14)
        layout.addStretch(1)
        layout.addWidget(self.busy_label)
        layout.addWidget(self.busy_bar, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.stop_button, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addStretch(1)
        return page

    def _build_table_page(self) -> QWidget:
        page = QWidget()
        self.table = ItemTable()
        self.table.detail = label(wrap=True)
        self.table.detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.table.detail.setContentsMargins(8, 4, 8, 2)
        self.table.detail.hide()
        self.table.items.check_changed.connect(lambda item, on: self._set_checked([item], on))
        self.table.check_requested.connect(self._set_checked)
        self.table.items.name_edited.connect(self._name_edited)
        self.table.reset_requested.connect(self._reset_names)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.table.detail)
        return page

    def _build_footer(self) -> QHBoxLayout:
        self.summary = label(style="muted")
        self.problems = ProblemLabel()
        self.problem_toggle = button("summary.only_problems", self._toggle_problems, "link")
        self.number_clashes = checkbox("summary.number_clashes")
        self.number_clashes.toggled.connect(self._inputs_changed)
        self.run_button = button("action.rename_none", self.rename, "primary")
        layout = QHBoxLayout()
        layout.setSpacing(10)
        layout.addWidget(self.summary)
        layout.addWidget(self.problems)
        layout.addWidget(self.problem_toggle)
        layout.addWidget(self.number_clashes)
        layout.addStretch(1)
        layout.addWidget(self.run_button)
        return layout

    # ---- 语言与模式 ----

    def set_language(self, code: str) -> None:
        i18n.set_language(code)
        self.settings.language = code
        self.settings.save()
        theme.refresh_all()

    def _retranslate(self) -> None:
        self.setWindowTitle(tr("app.name"))
        self._update_actions()

    @property
    def advanced(self) -> bool:
        return self.mode.value() == "advanced"

    def _show_mode(self) -> None:
        # 还没有文件时只留下“把文件拖到这里”这一件事
        started = bool(self.sources)
        self.open_button.setVisible(started)
        self.simple.setVisible(started and not self.advanced)
        self.rules.setVisible(started and self.advanced)
        self.filter_bar.setVisible(started and self.advanced)

    def _mode_changed(self) -> None:
        if self.advanced and not self.rules.cards:
            # 把简单模式里正在做的事带过来，接着往上加
            self.rules.blockSignals(True)
            self.rules.add_rules(self.simple.rules(len(self.plan.items)))
            self.rules.blockSignals(False)
            self.sort_mode.set_value(self.simple.sort())
        self._show_mode()
        self.settings.mode = self.mode.value()
        self.settings.save()
        self._inputs_changed()

    # ---- 界面状态 ----

    @property
    def _renaming(self) -> bool:
        return self._run_task is not None

    @property
    def _scanning(self) -> bool:
        return self._scan_task is not None

    def _show_message(
        self,
        title: Text,
        text: Text,
        button_key: str = "",
        action: Callable[[], None] | None = None,
    ) -> None:
        self._message = (title, text)
        self._message_button_key = button_key
        self._message_action = action
        self.message_button.setVisible(bool(button_key))
        self.pages.setCurrentIndex(Page.MESSAGE)

    def _show_busy(self, text: Callable[[], str]) -> None:
        self._busy_text = text
        self.busy_bar.setRange(0, 0)
        self.stop_button.setEnabled(True)
        self.pages.setCurrentIndex(Page.BUSY)

    def _read_undo_state(self) -> None:
        """读磁盘，只在可能变化时调用。"""
        latest = self.store.latest_undoable()
        self._undo_count = len(latest[1]) if latest else 0

    def _update_actions(self) -> None:
        """根据当前状态统一更新文字和可用操作。"""
        busy = self._renaming
        stale = self._refresh_timer.isActive() or self._scanning
        previewing = self.result is None and not busy
        ready = self.plan.count(Status.READY)
        loaded = self.scan is not None

        self.open_button.setEnabled(not busy)
        self.recursive.setEnabled(not busy)
        self.simple.setEnabled(not busy)
        self.rules.setEnabled(not busy)
        self.filter_bar.setEnabled(not busy)
        self.reload_action.setEnabled(bool(self.sources) and not busy)
        self.recursive.setVisible(
            loaded and (self.scan.has_subfolders or self.recursive.isChecked())
        )

        self.run_button.setVisible(self.result is None and bool(self.sources))
        self.run_button.setEnabled(previewing and not stale and ready > 0)
        if previewing and stale:
            self.run_button.setText(tr("action.updating"))
        elif ready:
            self.run_button.setText(tr("action.rename", n=ready))
        else:
            self.run_button.setText(tr("action.rename_none"))
        self.run_button.setToolTip("Ctrl+Enter")

        rows = self.result.items if self.result else self.plan.items
        self.export_action.setEnabled(not busy and not stale and bool(rows))
        key = "more.export_result" if self.result else "more.export_preview"
        self.export_action.setText(f"{tr(key)}\tCtrl+E")

        can_undo = not busy and self._undo_count > 0
        self.undo_button.setEnabled(can_undo)
        tip = tr("undo.tip", n=self._undo_count) if can_undo else tr("undo.none")
        self.undo_button.setToolTip(tip)
        self.undo_button.setAccessibleName(tip)

        self.busy_label.setText(self._busy_text())
        if self._message:
            self.message_title.setText(str(self._message[0]))
            self.message_text.setText(str(self._message[1]))
        if self._message_button_key:
            self.message_button.setText(tr(self._message_button_key))
        self._update_source()
        self._update_summary()

    def _update_source(self) -> None:
        if not self.sources:
            title, path = "", ""
        elif len(self.sources) == 1 and not (self.scan and self._picked_files()):
            title = os.path.basename(self.sources[0]) or self.sources[0]
            path = self.sources[0]
        else:
            title = tr("source.files", n=len(self.scan.entries if self.scan else self.sources))
            path = (self.scan and self.scan.root) or tr("source.places")
        self.source_title.setText(title)
        width = max(160, self.width() - 640)
        self.source_path.setText(
            self.source_path.fontMetrics().elidedText(path, Qt.TextElideMode.ElideMiddle, width)
        )
        self.source_path.setToolTip(path)
        self.source_path.setVisible(bool(path))

    def _picked_files(self) -> bool:
        """当前来源是逐个选择的文件，而不是整个文件夹。"""
        return any(os.path.dirname(path) in self.scan.occupied and path not in self.scan.occupied
                   for path in self.sources)  # fmt: skip

    def _update_summary(self) -> None:
        showing = self.pages.currentIndex() == Page.TABLE and self.result is None
        self.summary.setVisible(showing)
        problems = self.plan.count(Status.BLOCKED) if showing else 0
        if showing:
            parts = [tr("summary.total", n=len(self.plan.items))]
            unchanged = self.plan.count(Status.UNCHANGED)
            if unchanged and not self.table.items.idle:
                parts.append(tr("summary.unchanged", n=unchanged))
            if excluded := self.plan.count(Status.EXCLUDED):
                parts.append(tr("summary.excluded", n=excluded))
            self.summary.setText(tr("summary.separator").join(parts))
        self.problems.set_text(tr("summary.problems", n=problems) if problems else "")
        only = self.table.items.only_problems
        self.problem_toggle.setVisible(showing and (bool(problems) or only))
        self.problem_toggle.setText(tr("summary.show_all" if only else "summary.only_problems"))
        self.number_clashes.setVisible(
            showing and (self.plan.clashes > 0 or self.number_clashes.isChecked())
        )

    def _toggle_problems(self) -> None:
        self.table.items.set_only_problems(not self.table.items.only_problems)
        self._update_summary()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_source()

    # ---- 读取文件 ----

    def choose_files(self) -> None:
        if self._renaming:
            return
        paths, _ = QFileDialog.getOpenFileNames(
            self, tr("open.files_title"), self._start_folder(), f"{tr('open.all_files')} (*)"
        )
        if paths:
            self.load(paths)

    def choose_folder(self) -> None:
        if self._renaming:
            return
        path = QFileDialog.getExistingDirectory(self, tr("open.folder_title"), self._start_folder())
        if path:
            self.load([path])

    def _start_folder(self) -> str:
        return self.scan.root if self.scan else ""

    def load(self, paths: Sequence[str]) -> None:
        """打开一批新的文件或文件夹。"""
        if self._renaming or not paths:
            return
        self.excluded.clear()
        self.manual.clear()
        self._uncheck(self.recursive)
        self._uncheck(self.number_clashes)
        self.sources = list(dict.fromkeys(map(os.path.abspath, paths)))
        self._show_mode()
        self.reload()

    @staticmethod
    def _uncheck(box: QCheckBox) -> None:
        box.blockSignals(True)
        box.setChecked(False)
        box.blockSignals(False)

    def _recursive_changed(self) -> None:
        self.reload()

    def reload(self) -> None:
        if self._renaming or not self.sources:
            return
        self._cancel_scan()
        self._refresh_timer.stop()
        self.result = None
        self.plan = Plan()
        self._taken.clear()
        self.warning_bar.clear()
        self.message_bar.clear()
        sources, recursive = list(self.sources), self.recursive.isChecked()

        task = Task(lambda t: scan(sources, recursive, t.isInterruptionRequested, t.report), self)
        self._scan_task = task

        def progressed(count: int, _: int) -> None:
            if task is self._scan_task:
                self._busy_text = lambda: tr("busy.scan_count", n=count)
                self.busy_label.setText(self._busy_text())

        task.progressed.connect(progressed)
        task.succeeded.connect(lambda result: self._scan_finished(task, result))
        task.failed.connect(lambda error: self._scan_failed(task, error))
        task.finished.connect(task.deleteLater)
        self._show_busy(lambda: tr("busy.scan"))
        self._update_actions()
        task.start()

    def _cancel_scan(self) -> None:
        if self._scan_task:
            self._scan_task.requestInterruption()
            self._scan_task = None

    def _scan_finished(self, task: Task, result: ScanResult) -> None:
        if task is not self._scan_task:
            return  # 已经改选了别的文件
        self._scan_task = None
        self.scan = result
        notes = []
        if warning := self._location_warning():
            notes.append(warning)
        if result.problems:
            where, why = result.problems[0]
            notes.append(t("scan.problems", n=len(result.problems), where=where, why=why))
        if notes:
            self.warning_bar.show_message("warn", notes[0], notes[1:])
        self.refresh_preview()
        if not self.advanced and self.pages.currentIndex() == Page.TABLE:
            self.simple.focus_first()

    def _location_warning(self) -> Text | None:
        folders = {self.scan.root} if self.scan.root else self.scan.occupied
        return next(filter(None, map(location_warning, folders)), None)

    def _scan_failed(self, task: Task, error: Exception) -> None:
        if task is not self._scan_task:
            return
        self._scan_task = None
        self.scan = None
        if isinstance(error, ScanCancelled):
            self._show_stopped()
        else:
            reason = explain(error) if isinstance(error, OSError) else str(error)
            self._show_message(t("failed.title"), reason, "open.folder", self.choose_folder)
        self._update_actions()

    def _show_stopped(self) -> None:
        self._show_message(t("cancelled.title"), t("cancelled.text"), "more.reload", self.reload)

    def _read_taken_times(self, entries: Sequence[FileEntry]) -> None:
        """拍摄时间要逐个打开照片才能读到，所以用到时才读，并放在后台。"""

        def work(task: Task) -> dict[tuple[str, str], datetime | None]:
            found = {}
            for done, entry in enumerate(entries, 1):
                if task.isInterruptionRequested():
                    raise ScanCancelled
                found[entry.key] = taken_time(entry.folder, entry.name)
                task.report(done, len(entries))
            return found

        task = Task(work, self)
        self._scan_task = task
        started = time.monotonic()

        def progressed(done: int, total: int) -> None:
            if task is not self._scan_task or time.monotonic() - started < BUSY_DELAY_S:
                return
            if self.pages.currentIndex() != Page.BUSY:
                self._show_busy(str)
            self.busy_bar.setRange(0, total)
            self.busy_bar.setValue(done)
            self._busy_text = lambda: tr(
                "busy.progress", text=t("busy.photos"), done=done, total=total
            )
            self.busy_label.setText(self._busy_text())
            self._update_summary()

        def succeeded(found: dict) -> None:
            if task is self._scan_task:
                self._scan_task = None
                self._taken.update(found)
                self.refresh_preview()

        def failed(error: Exception) -> None:
            if task is not self._scan_task:
                return
            self._scan_task = None
            if isinstance(error, ScanCancelled):
                self._show_stopped()
            else:
                self._show_message(t("failed.title"), str(error), "more.reload", self.reload)
            self._update_actions()

        task.progressed.connect(progressed)
        task.succeeded.connect(succeeded)
        task.failed.connect(failed)
        task.finished.connect(task.deleteLater)
        self._update_actions()
        task.start()

    # ---- 预览 ----

    def _filter_mode_changed(self) -> None:
        self.filter_text.setVisible(self.filter_mode.value() != FilterMode.ALL)
        self.filter_text.clear()
        self._describe_filter()
        self._inputs_changed()

    def _describe_filter(self) -> None:
        extension = self.filter_mode.value() == FilterMode.EXTENSION
        self.filter_text.setAccessibleName(tr("filter.text"))
        self.filter_text.setPlaceholderText(
            tr("filter.extension_example" if extension else "filter.keyword_example")
        )

    def _inputs_changed(self) -> None:
        """稍等片刻再算，避免快速打字时反复计算；期间改名按钮不可用。"""
        if self._renaming:
            return
        if self.result is not None:
            self.reload()  # 看完结果直接接着改，不需要先退出结果
        elif self.scan is not None and not self._scanning:
            self._refresh_timer.start(REFRESH_DELAY_MS)
        self._update_actions()

    def refresh_preview(self) -> None:
        self._refresh_timer.stop()
        if self.scan is None or self.result is not None or self._scanning:
            return
        # 简单模式不受进阶模式中筛选条件的影响
        hidden = self.advanced and self.hidden_files.isChecked()
        entries = select_entries(
            self.scan.entries,
            self.filter_mode.value() if self.advanced else FilterMode.ALL,
            self.filter_text.text(),
            hidden,
            self.sort_mode.value() if self.advanced else self.simple.sort(),
        )
        included = sum(entry.key not in self.excluded for entry in entries)
        rules = self.rules.rules() if self.advanced else self.simple.rules(included)
        if needs_taken_time(rules) and (
            unread := [entry for entry in entries if entry.key not in self._taken]
        ):
            self._read_taken_times(unread)  # 读完后会再回到这里
            return
        self.plan = build_plan(
            entries,
            rules,
            self.scan.occupied,
            self.excluded,
            manual=self.manual,
            taken=self._taken,
            number_clashes=self.number_clashes.isChecked(),
        )
        idle = not any(rule.enabled and not rule.hint() for rule in rules)
        if entries:
            if not self.plan.count(Status.BLOCKED):
                self.table.items.only_problems = False
            self.table.show_items(
                self.plan.items,
                root=self.scan.root,
                headers=PREVIEW_HEADERS,
                checkable=True,
                idle=idle,
            )
            self.table.show_folders(len({e.folder for e in entries}) > 1)
            self.pages.setCurrentIndex(Page.TABLE)
            self._check_edited()
        elif any(hidden or not e.hidden for e in self.scan.entries):
            self._show_message(
                t("filtered.title"),
                t("filtered.text"),
                "filtered.clear",
                lambda: self.filter_mode.set_value(FilterMode.ALL),
            )
        elif self.scan.has_subfolders and not self.recursive.isChecked():
            self._show_message(
                t("none.title"),
                t("none.subfolders"),
                "none.include",
                lambda: self.recursive.setChecked(True),
            )
        elif self.scan.entries:
            self._show_message(
                t("hidden.title"), t("hidden.text"), "filter.hidden", self._show_hidden
            )
        else:
            self._show_message(t("none.title"), t("none.text"), "open.folder", self.choose_folder)
        self._update_actions()

    def _check_edited(self) -> None:
        """刚输入的名称有问题时，取消正在按下的改名按钮，让用户先看到。"""
        key, self._just_edited = self._just_edited, None
        if key and any(
            item.status == Status.BLOCKED and (item.folder, item.old_name) == key
            for item in self.plan.items
        ):
            self.run_button.setDown(False)

    def _show_hidden(self) -> None:
        self.hidden_files.setChecked(True)
        self.mode.set_value("advanced")

    def _set_checked(self, items: Sequence[PlanItem], checked: bool) -> None:
        keys = {(item.folder, item.old_name) for item in items}
        self.excluded = self.excluded - keys if checked else self.excluded | keys
        self._inputs_changed()

    def _name_edited(self, item: PlanItem, text: str) -> None:
        key = item.folder, item.old_name
        text = text.strip()
        if not text:
            self.manual.pop(key, None)  # 清空就是交还给规则决定
        elif text != item.new_name:
            self.manual[key] = text
        self._just_edited = key
        # 马上更新，但不停用改名按钮：点按钮本身就会结束输入，停用会让这一下点空
        self._refresh_timer.start(0)

    def _reset_names(self, items: Sequence[PlanItem]) -> None:
        for item in items:
            self.manual.pop((item.folder, item.old_name), None)
        self._inputs_changed()

    # ---- 改名与撤销 ----

    def rename(self) -> None:
        if self.table.finish_editing():
            return  # 先看到刚输入的名称有没有问题，再决定
        if self._refresh_timer.isActive() or not self.run_button.isEnabled():
            return
        if self.result is not None or self.pages.currentIndex() != Page.TABLE:
            return
        plan = self.plan  # 只执行用户此刻看到的这份预览
        if not confirm_risks(self, plan, self._location_warning()):
            return
        self._start_run(
            "busy.rename",
            lambda stop, report: run_plan(plan, self.store, should_stop=stop, on_progress=report),
            undo=False,
        )

    def undo_latest(self) -> None:
        if self._renaming:
            return
        latest = self.store.latest_undoable()
        if latest is None:
            self._read_undo_state()
            self._update_actions()
            return
        record, moves = latest
        plan = build_undo_plan(moves)
        if UndoDialog(self, record, plan).exec() == QDialog.DialogCode.Accepted:
            self._start_run(
                "busy.undo",
                lambda stop, report: run_undo(
                    record, plan, self.store, should_stop=stop, on_progress=report
                ),
                undo=True,
            )

    def _start_run(self, key: str, work: Callable[..., BatchResult], undo: bool) -> None:
        self._cancel_scan()
        self._refresh_timer.stop()
        self.result = None
        task = Task(lambda t: work(t.isInterruptionRequested, t.report), self)
        self._run_task = task

        def progressed(done: int, total: int) -> None:
            if task is self._run_task:
                self.busy_bar.setRange(0, total)
                self.busy_bar.setValue(done)
                self._busy_text = lambda: tr("busy.progress", text=t(key), done=done, total=total)
                self.busy_label.setText(self._busy_text())

        task.progressed.connect(progressed)
        task.succeeded.connect(lambda result: self._run_finished(result, undo))
        task.failed.connect(self._run_failed)
        task.finished.connect(task.deleteLater)
        self.message_bar.clear()
        self._show_busy(lambda: tr(key))
        self._update_actions()
        task.start()

    def stop_current(self) -> None:
        self.stop_button.setEnabled(False)
        if self._run_task:
            self._run_task.requestInterruption()
        elif self._scan_task:
            self._scan_task.requestInterruption()

    def _run_finished(self, result: BatchResult, undo: bool) -> None:
        self._run_task = None
        self.result = result
        self._read_undo_state()
        self._follow_new_names(result)
        success, skipped, failed = (
            result.count(o) for o in (Outcome.SUCCESS, Outcome.SKIPPED, Outcome.FAILED)
        )
        if success:
            title = t("result.restored" if undo else "result.renamed", n=success)
        else:
            title = t("result.none_restored" if undo else "result.none_renamed")
        details = []
        if result.stopped:
            details.append(t("result.stopped"))
        if failed or skipped:
            details.append(t("result.counts", success=success, skipped=skipped, failed=failed))
        if failed:
            details.append(t("result.reasons"))
        if result.needs_recovery:
            details.append(t("result.recovery"))
        actions = []
        if self._undo_count and not undo:
            actions.append((t("undo.button"), self.undo_latest))
        if self.sources:
            actions.append((t("action.continue"), self.continue_after_result))
        clean = success and not failed and not result.stopped
        self.message_bar.show_message("good" if clean else "warn", title, details, *actions)

        # 列表只保留有内容可看的行：真正处理过的，以及有原因的
        self.table.items.only_problems = False
        self.table.show_items(
            result.items,
            root=self.scan.root if self.scan else "",
            headers=UNDO_HEADERS if undo else PREVIEW_HEADERS,
        )
        self.table.show_folders(len({i.folder for i in result.items}) > 1)
        self.table.scrollToTop()
        self.pages.setCurrentIndex(Page.TABLE)
        if success and not undo:
            self._uncheck(self.number_clashes)
            self.simple.clear_text()
            self.rules.disable_all()
        self._update_actions()
        self._close_if_requested()

    def _follow_new_names(self, result: BatchResult) -> None:
        """逐个选择的文件改名后，来源路径也要跟着变，才能接着改。"""
        renamed = {
            os.path.join(item.folder, item.old_name): os.path.join(item.folder, item.new_name)
            for item in result.items
            if item.outcome == Outcome.SUCCESS
        }
        # 旧名称可能已经属于另一个文件，不能再套用之前的输入
        self.manual = {k: v for k, v in self.manual.items() if os.path.join(*k) not in renamed}
        self.sources = [renamed.get(path, path) for path in self.sources]

    def _run_failed(self, error: Exception) -> None:
        self._run_task = None
        self._read_undo_state()
        self._close_when_done = False
        if isinstance(error, HistoryUnavailable):
            title = t("result.not_started")
            text = t("result.history_failed", reason=error.args[0])
        else:
            title, text = t("result.crashed"), t("result.crashed_text", reason=error)
        if self.sources:
            self.reload()
        else:
            self.pages.setCurrentIndex(Page.WELCOME)
            self._update_actions()
        self.message_bar.show_message("warn", title, text)

    def continue_after_result(self) -> None:
        self.simple.reset()
        self.reload()

    # ---- 上次意外中断 ----

    def check_unfinished(self) -> None:
        """用消息条说明，不在启动时弹窗打断。"""
        for record in self.store.unfinished():
            time = f"{record.created:%Y-%m-%d %H:%M}"
            if record.stranded:
                self.message_bar.show_message(
                    "warn",
                    t("unfinished.title"),
                    t("unfinished.stranded", time=time, n=len(record.stranded)),
                    (t("unfinished.review"), lambda r=record: self._review_unfinished(r)),
                )
                return
            done = len(record.succeeded)
            actions = []
            if done and self._undo_count:
                actions.append((t("undo.button"), self.undo_latest))
            self.message_bar.show_message(
                "warn",
                t("unfinished.title"),
                t("unfinished.counts", time=time, done=done, rest=len(record.moves) - done),
                *actions,
            )
            self._forget_unfinished(record)

    def _forget_unfinished(self, record: Record) -> None:
        try:
            dismiss(record, self.store)
        except OSError as error:
            self.message_bar.show_message("warn", t("unfinished.log_failed"), explain(error))

    def _review_unfinished(self, record: Record) -> None:
        if self._renaming:
            return
        steps = [f"{m.old}  →  {m.new}" for _, _, m in record.recovery_steps()]
        shown = steps[:12]
        if len(steps) > 12:
            shown.append(tr("unfinished.more", n=len(steps)))
        folder = record.moves[record.stranded[0]].folder
        if not ask(
            self,
            t("unfinished.title"),
            t("unfinished.ask"),
            t("unfinished.steps", steps="\n".join(shown), folder=folder),
            t("unfinished.accept"),
            t("unfinished.later"),
        ):
            return
        try:
            errors = recover(record, self.store)
        except OSError as error:
            self.message_bar.show_message("warn", t("unfinished.log_failed"), explain(error))
            return
        if not errors:
            self.message_bar.show_message("good", t("unfinished.done"))
        elif ask(
            self,
            t("unfinished.failed"),
            "\n".join(map(str, errors[:8])),
            t("unfinished.failed_detail"),
            t("unfinished.forget"),
            t("unfinished.retry"),
        ):
            self._forget_unfinished(record)
        self._read_undo_state()
        self._update_actions()

    # ---- 其他操作 ----

    def export_csv(self) -> None:
        items = self.result.items if self.result else self.plan.items
        if self._renaming or not items:
            return
        documents = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.DocumentsLocation
        )
        name = tr("export.result_name" if self.result else "export.preview_name")
        path, _ = QFileDialog.getSaveFileName(
            self,
            tr("export.title"),
            os.path.join(documents, f"{name}_{datetime.now():%Y%m%d-%H%M%S}.csv"),
            f"{tr('export.type')} (*.csv)",
        )
        if not path:
            return
        try:
            write_csv(path, map(csv_row, items))
        except OSError as error:
            self.message_bar.show_message("warn", t("export.failed"), explain(error))
            return
        folder = QUrl.fromLocalFile(str(Path(path).parent))
        self.message_bar.show_message(
            "good",
            t("export.done", n=len(items)),
            path,
            (t("export.reveal"), lambda: QDesktopServices.openUrl(folder)),
        )

    def open_history_folder(self) -> None:
        if self.store.folder.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.folder)))
        else:
            self.message_bar.show_message("info", t("history.none"), t("history.none_text"))

    def show_about(self) -> None:
        tell(self, t("more.about"), t("about.text", version=__version__))

    def _set_dragging(self, active: bool) -> None:
        self.drop_frame.set_active(active)
        self.welcome_title.setText(tr("empty.drop" if active else "empty.title"))

    def dragEnterEvent(self, event) -> None:
        if not self._renaming and self._dropped_paths(event):
            event.acceptProposedAction()
            self._set_dragging(True)

    def dragLeaveEvent(self, event) -> None:
        self._set_dragging(False)

    def dropEvent(self, event) -> None:
        self._set_dragging(False)
        if paths := self._dropped_paths(event):
            event.acceptProposedAction()
            self.load(paths)

    @staticmethod
    def _dropped_paths(event) -> list[str]:
        paths = [url.toLocalFile() for url in event.mimeData().urls()]
        return [path for path in paths if path and os.path.exists(path)]

    # ---- 关闭 ----

    def closeEvent(self, event) -> None:
        if self._renaming and not self._close_when_done:
            stop = ask(
                self,
                t("close.title"),
                t("close.text"),
                t("close.detail"),
                t("close.accept"),
                t("close.reject"),
            )
            if self._renaming:  # 对话框打开期间可能已经处理完
                if stop:
                    self._close_when_done = True
                    self.stop_current()
                event.ignore()
                return
            if not stop:
                event.ignore()
                return
        elif self._renaming:
            event.ignore()
            return
        for task in self.findChildren(Task):
            task.requestInterruption()
            task.wait()
        event.accept()

    def _close_if_requested(self) -> None:
        if self._close_when_done:
            self._close_when_done = False
            QTimer.singleShot(0, self.close)
