"""界面测试：驱动真实窗口走完整流程。确认框用替身应答，其余都是真的。"""

from __future__ import annotations

import csv
import os
import threading
import time
from datetime import datetime

import pytest

if os.environ.get("CI") or not os.environ.get("RENAME_PREVIEWER_SHOW_UI"):
    os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QDialog, QFileDialog, QPushButton

from conftest import contents, make
from rename_previewer.app import create_app
from rename_previewer.core import fs
from rename_previewer.core.executor import Outcome, run_plan
from rename_previewer.core.planner import Plan, PlanItem, Status
from rename_previewer.core.rules import (
    RULE_TYPES,
    AddNumber,
    AddText,
    CaseStyle,
    ChangeCase,
    DateSource,
    Position,
    RemoveBrackets,
    RemoveChars,
    ReplaceText,
    Scope,
    presets,
)
from rename_previewer.core.scanner import FilterMode, SortMode
from rename_previewer.ui import dialogs, main_window, rule_panel, theme
from rename_previewer.ui.main_window import MainWindow, Page
from rename_previewer.ui.rule_panel import RuleCard
from rename_previewer.ui.table import FOLDER, STATUS, changed_ranges, removed_ranges


@pytest.fixture(scope="session")
def app():
    return create_app(["test"])


@pytest.fixture
def window(app, store, monkeypatch):
    for module in (main_window, dialogs):
        for name in ("ask", "tell"):
            monkeypatch.setattr(module, name, unexpected_dialog)
    window = MainWindow(store)
    window.show()
    yield window
    wait(lambda: not window._renaming)
    window.close()


@pytest.fixture
def advanced(window):
    window.mode.set_value("advanced")
    return window


def unexpected_dialog(*args, **_):
    raise AssertionError(f"不应弹出对话框：{args[1:]}")


def wait(condition, timeout=10):
    from PySide6.QtWidgets import QApplication

    end = time.monotonic() + timeout
    while not condition():
        QApplication.processEvents()
        if time.monotonic() > end:
            raise AssertionError("等待超时")
        time.sleep(0.002)
    QApplication.processEvents()


def settled(window):
    return not (window._scanning or window._renaming or window._refresh_timer.isActive())


def load(window, *paths):
    window.load([str(path) for path in paths])
    wait(lambda: settled(window))


def accept_dialogs(monkeypatch, answer=True):
    seen = []

    def ask(parent, title, text, detail, accept, reject):
        seen.append((str(title), str(text), str(detail)))
        return answer

    for module in (main_window, dialogs):
        monkeypatch.setattr(module, "ask", ask)
    return seen


def accept_undo(monkeypatch):
    monkeypatch.setattr(main_window.UndoDialog, "exec", lambda self: QDialog.DialogCode.Accepted)


def cell(window, row, column):
    return window.table.items.index(row, column).data()


def run(window):
    window.run_button.click()
    wait(lambda: settled(window))


def names(window):
    wait(lambda: settled(window))
    return [item.new_name for item in window.plan.items]


# ---- 简单模式 ----


def test_simple_flow_needs_no_dialog(window, folder, monkeypatch):
    """拖入、打字、点一次按钮；再点撤销。"""
    make(folder, "b.jpg", "a.jpg")
    before = contents(folder)
    assert window.pages.currentIndex() == Page.WELCOME
    assert not window.simple.isVisible() and not window.run_button.isVisible()

    load(window, folder)
    assert window.simple.isVisible() and not window.rules.isVisible()
    assert not window.run_button.isEnabled()
    window.simple.inputs["name"]["name"].setText("旅行")
    assert not window.run_button.isEnabled()  # 预览更新之前不能执行
    wait(lambda: settled(window))
    assert cell(window, 0, 0) == "a.jpg" and cell(window, 0, 1) == "旅行 01.jpg"
    assert window.run_button.text() == "改名 2 个文件"
    assert contents(folder) == before

    run(window)
    assert contents(folder) == {"旅行 01.jpg": "a.jpg", "旅行 02.jpg": "b.jpg"}
    assert window.message_bar.title.text() == "已改名 2 个文件"
    assert cell(window, 0, STATUS) == "成功"

    accept_undo(monkeypatch)
    window.message_bar.actions[0].click()
    wait(lambda: settled(window))
    assert contents(folder) == before
    assert window.message_bar.title.text() == "已恢复 2 个文件的名称"
    assert not window.undo_button.isEnabled()


def test_single_file_gets_the_name_without_a_number(window, folder):
    make(folder, "IMG_2041.jpg", "别的.jpg")
    load(window, folder / "IMG_2041.jpg")
    window.simple.inputs["name"]["name"].setText("封面")
    assert names(window) == ["封面.jpg"]
    assert window.source_title.text() == "1 个文件"
    run(window)
    assert set(contents(folder)) == {"封面.jpg", "别的.jpg"}


def test_picked_files_can_be_renamed_again(window, folder):
    make(folder, "a.jpg", "b.jpg", "c.jpg")
    load(window, folder / "a.jpg", folder / "b.jpg")
    window.simple.tasks.set_value("text")
    window.simple.inputs["text"]["text"].setText("x")
    wait(lambda: settled(window))
    run(window)
    # 不用先关掉结果，直接输入就开始下一轮，而且跟着新名称走
    window.simple.inputs["text"]["text"].setText("y")
    assert names(window) == ["yxa.jpg", "yxb.jpg"]


@pytest.mark.parametrize(
    ("task", "values", "expected"),
    [
        ("text", {"text": "x_"}, "x_a b.TXT"),
        ("replace", {"find": " ", "replacement": "-"}, "a-b.TXT"),
        ("replace", {"find": "a"}, " b.TXT"),
        ("number", {}, "01_a b.TXT"),
        ("date", {}, "2001-09-09_a b.TXT"),
        ("remove", {"removed_text": " b"}, "a.TXT"),
        ("remove", {}, "a b.TXT"),
        ("case", {}, "a b.TXT"),
        ("text", {}, "a b.TXT"),
    ],
)
def test_every_simple_task(window, folder, task, values, expected):
    make(folder, "a b.TXT")
    moment = datetime(2001, 9, 9, 12).timestamp()
    os.utime(folder / "a b.TXT", (moment, moment))
    load(window, folder)
    window.simple.tasks.set_value(task)
    for name, value in values.items():
        window.simple.inputs[task][name].setText(value)
    assert names(window) == [expected]


def test_input_is_cleared_after_success(window, folder):
    make(folder, "a")
    load(window, folder)
    window.simple.tasks.set_value("text")
    window.simple.inputs["text"]["text"].setText("x")
    wait(lambda: settled(window))
    run(window)
    assert window.result is not None  # 清空输入不会把结果顶掉
    assert window.simple.inputs["text"]["text"].text() == ""


def test_continue_after_numbering_does_not_number_again(window, folder):
    make(folder, "a")
    load(window, folder)
    window.simple.tasks.set_value("number")
    wait(lambda: settled(window))
    run(window)
    window.continue_after_result()
    assert names(window) == ["01_a"]
    assert window.plan.count(Status.READY) == 0


def test_moving_to_advanced_keeps_the_work_in_progress(window, folder):
    make(folder, "a.txt", "b.txt")
    load(window, folder)
    window.simple.inputs["name"]["name"].setText("旅行")
    before = names(window)
    window.mode.set_value("advanced")
    assert names(window) == before == ["旅行 01.txt", "旅行 02.txt"]
    assert len(window.rules.cards) == 2
    assert window.settings.mode == "advanced"


def test_advanced_filter_does_not_affect_simple_mode(advanced, folder):
    make(folder, "a.txt", "b.jpg")
    load(advanced, folder)
    advanced.filter_mode.set_value(FilterMode.EXTENSION)
    advanced.filter_text.setText("jpg")
    assert len(names(advanced)) == 1
    advanced.mode.set_value("simple")
    assert len(names(advanced)) == 2


# ---- 拖放 ----


def drop(window, *paths):
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    copy, left, none = (
        Qt.DropAction.CopyAction,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
    )
    enter = QDragEnterEvent(QPointF(9, 9), copy, data, left, none)
    window.dragEnterEvent(enter)
    if enter.isAccepted():
        assert window.drop_frame.active
        window.dropEvent(QDropEvent(QPointF(9, 9), copy, data, left, none))
        assert not window.drop_frame.active
    wait(lambda: settled(window))


def test_drop_files_and_folder(window, folder):
    make(folder, "a", "b", "子/c")
    drop(window, folder / "a", folder / "子")
    assert sorted(item.old_name for item in window.plan.items) == ["a", "c"]
    drop(window, folder)
    assert sorted(item.old_name for item in window.plan.items) == ["a", "b"]
    drop(window, folder / "不存在")
    assert len(window.plan.items) == 2


# ---- 语言与外观 ----


def test_language_switches_everything_at_once(advanced, folder):
    make(folder, "a1", "b1", "c")
    load(advanced, folder)
    advanced.rules.add_rules([RemoveChars()])
    wait(lambda: settled(advanced))
    advanced.set_language("en")
    texts = [w.text() for w in advanced.findChildren(QAbstractButton) if w.isVisible()]
    texts += [cell(advanced, r, STATUS) for r in range(3)]
    texts += [advanced.summary.text(), advanced.problems.text(), advanced.windowTitle()]
    texts += [advanced.sort_mode.currentText(), advanced.table.items.headerData(
        1, Qt.Orientation.Horizontal)]  # fmt: skip
    assert not [text for text in texts if any("\u4e00" <= c <= "\u9fff" for c in text)]
    assert cell(advanced, 0, STATUS).startswith("2 files would get")
    assert advanced.settings.language == "en"
    advanced.set_language("zh")
    assert advanced.windowTitle() == "批量文件改名预览器"


def test_results_follow_the_language(window, folder):
    make(folder, "a")
    load(window, folder)
    window.simple.inputs["name"]["name"].setText("b")
    wait(lambda: settled(window))
    run(window)
    window.set_language("en")
    assert window.message_bar.title.text() == "Renamed 1 file"
    assert cell(window, 0, STATUS) == "Done"
    assert [a.text() for a in window.message_bar.actions] == ["Undo", "Rename more"]


def contrast(a, b):
    def luminance(value):
        channels = [getattr(QColor(value), c)() for c in ("redF", "greenF", "blueF")]
        r, g, b = (c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


@pytest.mark.parametrize("colors", [theme.LIGHT, theme.DARK], ids=["light", "dark"])
def test_text_contrast(colors):
    c = colors
    pairs = [(c.label, x) for x in (c.window, c.card, c.field, c.field_hover, c.segment)]
    pairs += [(c.label, x) for x in (c.selection, c.good_tint, c.warn_tint, c.accent_tint)]
    pairs += [(c.label2, x) for x in (c.window, c.card, c.field, c.selection)]
    pairs += [(x, y) for x in (c.good, c.bad, c.warn) for y in (c.card, c.selection)]
    pairs += [(c.warn, c.window), (c.warn, c.warn_tint), (c.good, c.good_tint)]
    pairs += [(c.accent_text, x) for x in (c.window, c.card, c.accent_tint, c.selection)]
    pairs += [("#ffffff", c.accent_fill), ("#ffffff", c.accent_hover)]
    assert {pair: round(contrast(*pair), 2) for pair in pairs if contrast(*pair) < 4.5} == {}


def test_follows_the_system_appearance(app, window):
    # 无界面环境不支持真正切换系统外观，这里直接发出同一个信号
    changed = app.styleHints().colorSchemeChanged
    changed.emit(Qt.ColorScheme.Dark)
    assert theme.colors is theme.DARK
    assert theme.DARK.window in app.styleSheet()
    changed.emit(Qt.ColorScheme.Light)
    assert theme.colors is theme.LIGHT


def test_changed_parts_of_the_name():
    assert changed_ranges("a b.txt", "a-b.txt") == ((1, 2),)
    assert changed_ranges("清单.txt", "2026_清单.txt") == ((0, 5),)
    assert changed_ranges("IMG 2041.jpg", "旅行 01.jpg") == ((0, 5),)
    assert changed_ranges("a.txt", "a.md") == ((1, 4),)
    assert changed_ranges("abc.txt", "bc.txt") == ()


def test_every_button_has_a_name(advanced, folder):
    make(folder, "a")
    load(advanced, folder)
    advanced.rules.add_rules([kind() for kind in RULE_TYPES])
    unnamed = [
        button
        for button in advanced.findChildren(QPushButton)
        if button.isVisibleTo(advanced) and not (button.text() or button.accessibleName())
    ]
    assert unnamed == []


# ---- 列表 ----


def test_checkbox_click_and_header(window, folder):
    make(folder, "a", "b", "c")
    load(window, folder)
    window.simple.tasks.set_value("number")
    wait(lambda: settled(window))
    table = window.table
    rect = table.visualRect(table.items.index(0, 0))
    left = Qt.MouseButton.LeftButton
    QTest.mouseClick(table.viewport(), left, pos=QPoint(rect.left() + 16, rect.center().y()))
    wait(lambda: settled(window))
    assert names(window) == ["a", "01_b", "02_c"]
    assert cell(window, 0, STATUS) == "未勾选"
    assert table.checks.state == Qt.CheckState.PartiallyChecked
    # 点名称只是选中这一行
    QTest.mouseClick(table.viewport(), left, pos=QPoint(rect.left() + 80, rect.center().y()))
    assert names(window)[0] == "a"
    # 空格键也能切换
    QTest.keyClick(table, Qt.Key.Key_Space)
    assert names(window)[0] == "01_a"
    header = table.checks.viewport()
    QTest.mouseClick(header, left, pos=QPoint(16, 12))
    wait(lambda: settled(window))
    assert window.plan.count(Status.EXCLUDED) == 3
    assert not window.run_button.isEnabled()
    QTest.mouseClick(header, left, pos=QPoint(16, 12))
    assert names(window) == ["01_a", "02_b", "03_c"]


def test_keep_only_selected_rows(window, folder):
    make(folder, "a", "b", "c")
    load(window, folder)
    window.table.selectRow(1)
    window.table._only_selected.trigger()
    wait(lambda: settled(window))
    assert [i.old_name for i in window.plan.items if i.status != Status.EXCLUDED] == ["b"]


def test_problems_are_explained_and_can_be_shown_alone(advanced, folder):
    make(folder, "a1", "b1", "c2")
    load(advanced, folder)
    advanced.rules.add_rules([RemoveChars()])
    wait(lambda: settled(advanced))
    assert advanced.problems.text() == "2 个有问题，会保留原名"
    assert advanced.run_button.text() == "改名 1 个文件"
    advanced.problem_toggle.click()
    assert advanced.table.items.rowCount() == 2
    advanced.table.selectRow(0)
    assert "重名自动加序号" in advanced.table.detail.text()
    # 问题解决后自动回到全部
    advanced.rules.clear()
    wait(lambda: settled(advanced))
    assert advanced.table.items.rowCount() == 3
    assert not advanced.problem_toggle.isVisible()


def test_status_is_visible_without_scrolling(advanced, folder):
    make(folder, "a1", "b1")
    load(advanced, folder)
    advanced.set_language("en")
    advanced.resize(advanced.minimumSize())
    wait(lambda: settled(advanced))
    assert not advanced.table.horizontalScrollBar().isVisible()
    assert advanced.table.columnWidth(STATUS) >= 130


def test_folder_column_appears_only_when_useful(window, folder):
    make(folder, "a.txt", "子/b.txt")
    load(window, folder)
    assert window.table.isColumnHidden(FOLDER)
    assert window.recursive.isVisible()
    window.recursive.setChecked(True)
    wait(lambda: settled(window))
    assert not window.table.isColumnHidden(FOLDER)
    assert cell(window, 1, FOLDER) == os.path.join("文件", "子")


# ---- 页面状态 ----


def test_empty_loading_and_no_match_states(window, folder, tmp_path):
    empty = tmp_path / "空"
    empty.mkdir()
    window.load([str(empty)])
    assert window.pages.currentIndex() == Page.BUSY
    wait(lambda: settled(window))
    assert window.message_title.text() == "这个文件夹里没有文件"

    make(empty, "子/x.txt")
    load(window, empty)
    assert window.message_button.text() == "包含子文件夹"
    window.message_button.click()
    assert len(names(window)) == 1

    make(folder, "a.txt")
    load(window, folder)
    window.mode.set_value("advanced")
    window.filter_mode.set_value(FilterMode.EXTENSION)
    window.filter_text.setText("jpg")
    wait(lambda: settled(window))
    assert window.message_title.text() == "没有符合条件的文件"
    window.message_button.click()
    assert len(names(window)) == 1

    load(window, tmp_path / "不存在")
    assert window.message_title.text() == "打不开这个位置"
    assert "找不到" in window.message_text.text()
    assert not window.run_button.isEnabled()


# ---- 进阶模式 ----


def test_rules_can_be_edited_reordered_disabled_and_cleared(advanced, folder):
    make(folder, "abc.txt")
    load(advanced, folder)
    panel = advanced.rules
    panel.add_rules([AddText(text="XY"), RemoveChars(count=1)])
    assert names(advanced) == ["Yabc.txt"]
    panel.cards[0].down.click()
    assert names(advanced) == ["XYbc.txt"]
    assert [c.enabled.text() for c in panel.cards] == ["1. 删除字符", "2. 添加文字"]
    panel.cards[1].inputs["text"].setText("新")
    assert names(advanced) == ["新bc.txt"]
    panel.cards[0].enabled.setChecked(False)
    assert names(advanced) == ["新abc.txt"]
    panel.cards[1].inputs["scope"].set_value(Scope.EXTENSION)
    assert names(advanced) == ["abc.新txt"]
    panel.cards[0].remove.click()
    assert len(panel.cards) == 1
    panel.clear_button.click()
    assert names(advanced) == ["abc.txt"]
    assert panel.empty.isVisible()


def test_rules_are_paused_after_success(advanced, folder):
    make(folder, "a")
    load(advanced, folder)
    advanced.rules.add_rules([AddText(text="x")])
    wait(lambda: settled(advanced))
    run(advanced)
    assert not advanced.rules.cards[0].enabled.isChecked()
    assert advanced.result is not None
    advanced.rules.cards[0].enabled.setChecked(True)
    assert names(advanced) == ["xxa"]


def test_every_rule_type_and_preset_survives_the_editor(app):
    rules = [kind() for kind in RULE_TYPES] + [rule for _, rule in presets()]
    rules.append(ChangeCase(style=CaseStyle.TITLE, scope=Scope.FULL, enabled=False))
    for rule in rules:
        assert RuleCard(rule).rule() == rule


def test_space_in_find_box_is_explained(app):
    assert "1 个空格" in RuleCard(ReplaceText(find=" ")).hint.text()


def test_sorting_controls_numbering(advanced, folder):
    make(folder, "a", "b")
    os.utime(folder / "a", (2000, 2000))
    os.utime(folder / "b", (1000, 1000))
    load(advanced, folder)
    advanced.rules.add_rules([AddNumber(digits=1)])
    advanced.sort_mode.set_value(SortMode.OLDEST)
    assert names(advanced) == ["1_b", "2_a"]


# ---- 安全 ----


def test_risky_rename_asks_first(advanced, folder, monkeypatch):
    make(folder, "a.txt")
    load(advanced, folder)
    advanced.rules.add_rules([ReplaceText(find="txt", replacement="md", scope=Scope.EXTENSION)])
    wait(lambda: settled(advanced))
    seen = accept_dialogs(monkeypatch, answer=False)
    run(advanced)
    assert "扩展名会改变" in seen[0][2]
    assert set(contents(folder)) == {"a.txt"}
    accept_dialogs(monkeypatch)
    run(advanced)
    assert set(contents(folder)) == {"a.md"}


def test_system_folder_asks_first(window, folder, monkeypatch):
    make(folder, "a.txt")
    monkeypatch.setenv("ProgramData", str(folder))
    load(window, folder)
    assert "系统或程序文件夹" in window.warning_bar.title.text()
    window.simple.inputs["name"]["name"].setText("b")
    wait(lambda: settled(window))
    seen = accept_dialogs(monkeypatch, answer=False)
    run(window)
    assert len(seen) == 1 and set(contents(folder)) == {"a.txt"}


def test_undo_dialog_previews_and_can_be_cancelled(window, folder, store, monkeypatch):
    make(folder, "a", "b")
    run_plan(Plan([PlanItem(str(folder), n, "x" + n, Status.READY) for n in "ab"]), store)
    make(folder, "a")
    before = contents(folder)
    shown = []

    def reject(dialog):
        shown.append(dialog)
        return QDialog.DialogCode.Rejected

    monkeypatch.setattr(main_window.UndoDialog, "exec", reject)
    window.undo_latest()
    [dialog] = shown
    assert dialog.accept_button.text() == "恢复 1 个文件"
    assert dialog.table.items.index(1, 1).data() == "b"
    assert "无法恢复" in dialog.table.items.index(0, STATUS).data()
    dialog.table.selectRow(0)
    assert "请换一个名称，或先处理那一个" in dialog.table.detail.text()
    assert contents(folder) == before


def test_export_preview_and_result(window, folder, tmp_path, monkeypatch):
    make(folder, "a.txt")
    load(window, folder)
    window.simple.inputs["name"]["name"].setText("b")
    wait(lambda: settled(window))
    target = tmp_path / "导出.csv"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), ""))

    def exported():
        window.export_csv()
        with open(target, encoding="utf-8-sig", newline="") as stream:
            return list(csv.reader(stream))[1]

    assert exported() == ["a.txt", "b.txt", str(folder), "将改名", ""]
    assert window.message_bar.title.text() == "已导出 1 行"
    run(window)
    assert exported() == ["a.txt", "b.txt", str(folder), "成功", ""]
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(tmp_path), ""))
    window.export_csv()
    assert window.message_bar.title.text() == "导出失败"


def test_history_failure_changes_nothing(window, folder, store, monkeypatch):
    make(folder, "a.txt")
    load(window, folder)
    window.simple.inputs["name"]["name"].setText("b")
    wait(lambda: settled(window))

    def fail(*_, **__):
        raise PermissionError(13, "x")

    monkeypatch.setattr(store, "start", fail)
    run(window)
    assert window.message_bar.title.text() == "没有开始改名"
    assert set(contents(folder)) == {"a.txt"}


def start_slow_run(window, folder, monkeypatch):
    make(folder, *(f"{i}.txt" for i in range(20)))
    load(window, folder)
    window.simple.tasks.set_value("text")
    window.simple.inputs["text"]["text"].setText("x")
    wait(lambda: settled(window))
    threads = []

    def slow(where, old, new, real=fs.rename_no_replace):
        threads.append(threading.current_thread())
        time.sleep(0.05)
        real(where, old, new)

    monkeypatch.setattr(fs, "rename_no_replace", slow)
    window.run_button.click()
    wait(lambda: len(threads) >= 2)
    assert threading.main_thread() not in threads


def test_stop_during_rename(window, folder, monkeypatch):
    start_slow_run(window, folder, monkeypatch)
    assert not window.undo_button.isEnabled() and not window.simple.isEnabled()
    window.stop_button.click()
    wait(lambda: settled(window))
    done = window.result.count(Outcome.SUCCESS)
    assert 0 < done < 20
    assert "你中途停止了操作" in window.message_bar.text.text()
    assert sum(name.startswith("x") for name in contents(folder)) == done


def test_closing_during_rename_waits_for_a_safe_point(window, folder, store, monkeypatch):
    seen = accept_dialogs(monkeypatch)
    start_slow_run(window, folder, monkeypatch)
    window.close()
    assert window.isVisible()
    assert seen[-1][0] == "正在处理文件"
    wait(lambda: not window.isVisible())
    assert store.unfinished() == []
    assert len(store.latest_undoable()[1]) == sum(n.startswith("x") for n in contents(folder))


def test_callbacks_run_on_the_main_thread(window, folder, monkeypatch):
    threads = []
    original = window._scan_finished
    monkeypatch.setattr(
        window,
        "_scan_finished",
        lambda *args: (threads.append(threading.current_thread()), original(*args)),
    )
    make(folder, "a")
    load(window, folder)
    assert threads == [threading.main_thread()]


def test_switching_folder_while_scanning_ignores_the_old_result(window, folder, tmp_path):
    make(folder, "旧.txt")
    other = tmp_path / "另一个"
    other.mkdir()
    make(other, "新.txt")
    window.load([str(folder)])
    window.load([str(other)])
    wait(lambda: settled(window))
    assert [item.old_name for item in window.plan.items] == ["新.txt"]


def test_interrupted_swap_is_offered_without_a_startup_dialog(window, folder, store, monkeypatch):
    make(folder, "a", "b")
    calls = []

    def broken(where, old, new):
        calls.append(old)
        if len(calls) >= 2:
            raise PermissionError(13, "x")
        fs.rename_no_replace(where, old, new)

    swap = [("a", "b"), ("b", "a")]
    run_plan(
        Plan([PlanItem(str(folder), old, new, Status.READY) for old, new in swap]),
        store,
        rename=broken,
    )
    before = contents(folder)
    window.check_unfinished()  # 只显示消息条；弹窗会让测试失败
    assert window.message_bar.title.text() == "上次的操作没有做完"

    accept_dialogs(monkeypatch, answer=False)
    window.message_bar.actions[0].click()
    assert contents(folder) == before  # 用户没同意就不动

    accept_dialogs(monkeypatch)
    window.message_bar.actions[0].click()
    assert contents(folder) == {"a": "a", "b": "b"}
    assert window.message_bar.title.text() == "已恢复原名"
    assert store.unfinished() == []


def test_default_button_of_confirmation_is_the_safe_one(app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    monkeypatch.setattr(QMessageBox, "exec", lambda self: self.defaultButton().click())
    assert dialogs.ask(None, "t", "x", "y", "执行", "返回") is False


# ---- 单独修改一个名称 ----

NEW = 1


def editor(window):
    return window.table.indexWidget(window.table.currentIndex())


def editing(window):
    return window.table.state() == window.table.State.EditingState


def press(window, key):
    box = editor(window)
    QTest.keyClick(box, key)
    # 回车由 Qt 排队提交，要先等输入框真的关上
    wait(lambda: editor(window) is not box)
    wait(lambda: settled(window))


def type_name(window, row, text, key=Qt.Key.Key_Return):
    """双击新名称，像资源管理器那样直接输入。"""
    table = window.table
    if not editing(window):
        spot = table.visualRect(table.items.index(row, NEW)).center()
        QTest.mouseDClick(table.viewport(), Qt.MouseButton.LeftButton, pos=spot)
    assert editing(window)
    QTest.keyClicks(editor(window), text)
    if key:
        press(window, key)


def test_edit_one_name(window, folder, monkeypatch):
    make(folder, "a.jpg", "b.jpg", "c.jpg")
    load(window, folder)
    window.simple.inputs["name"]["name"].setText("trip")
    wait(lambda: settled(window))
    type_name(window, 1, "cover")  # 只选中主名，扩展名还在
    assert names(window) == ["trip 01.jpg", "cover.jpg", "trip 03.jpg"]
    assert cell(window, 1, STATUS) == "将改名（手动修改）"
    window.simple.inputs["name"]["name"].setText("x")  # 继续调整规则也不会冲掉
    assert names(window) == ["x 01.jpg", "cover.jpg", "x 03.jpg"]
    run(window)
    assert contents(folder) == {"x 01.jpg": "a.jpg", "cover.jpg": "b.jpg", "x 03.jpg": "c.jpg"}
    assert window.manual == {}
    accept_undo(monkeypatch)
    window.undo_latest()
    wait(lambda: settled(window))
    assert set(contents(folder)) == {"a.jpg", "b.jpg", "c.jpg"}


def test_names_can_be_typed_without_any_rule(window, folder):
    make(folder, "a.jpg", "b.jpg", "c.jpg")
    load(window, folder)
    type_name(window, 0, "one", Qt.Key.Key_Tab)
    wait(lambda: editing(window))  # Tab 接着改下一个
    type_name(window, 1, "two", Qt.Key.Key_Tab)
    wait(lambda: editing(window))
    press(window, Qt.Key.Key_Escape)
    assert names(window) == ["one.jpg", "two.jpg", "c.jpg"]
    assert window.run_button.text() == "改名 2 个文件"


def test_edit_can_be_reset(window, folder):
    make(folder, "a.jpg", "b.jpg")
    load(window, folder)
    window.simple.tasks.set_value("number")
    wait(lambda: settled(window))
    table = window.table
    table.selectRow(0)
    assert not table._reset_action.isEnabled()
    table._edit_action.trigger()
    type_name(window, 0, "x")
    assert names(window) == ["x.jpg", "02_b.jpg"] and table._reset_action.isEnabled()
    table._reset_action.trigger()
    assert names(window) == ["01_a.jpg", "02_b.jpg"]
    # 清空也等于交还给规则；原样按回车不算修改
    type_name(window, 0, "x")
    table.edit_name(0)
    editor(window).clear()
    press(window, Qt.Key.Key_Return)
    assert names(window) == ["01_a.jpg", "02_b.jpg"]
    type_name(window, 0, "")
    assert window.manual == {}


def test_ctrl_enter_while_typing_does_not_rename_yet(window, folder):
    make(folder, "a.jpg")
    load(window, folder)
    type_name(window, 0, "x", key=None)
    window.rename()
    wait(lambda: settled(window))
    assert names(window) == ["x.jpg"] and set(contents(folder)) == {"a.jpg"}


@pytest.mark.parametrize(("text", "renamed"), [("x", True), ("a/b", False)])
def test_clicking_rename_while_typing(window, folder, text, renamed):
    """一次点击就够；但刚输入的名称有问题时先停下来。"""
    make(folder, "a.jpg", "b.jpg")
    load(window, folder)
    window.simple.tasks.set_value("number")
    wait(lambda: settled(window))
    type_name(window, 0, text, key=None)
    window.table.setFocus()  # 真实点击会先让输入框失去焦点
    QTest.mousePress(window.run_button, Qt.MouseButton.LeftButton)
    wait(lambda: not window._refresh_timer.isActive())
    QTest.mouseRelease(window.run_button, Qt.MouseButton.LeftButton)
    wait(lambda: settled(window))
    assert (window.result is not None) == renamed
    assert ("x.jpg" in contents(folder)) == renamed
    if not renamed:
        assert set(contents(folder)) == {"a.jpg", "b.jpg"}


def test_results_and_unchecked_files_cannot_be_edited(window, folder):
    make(folder, "a.jpg", "b.jpg")
    load(window, folder)
    window._set_checked([window.plan.items[0]], False)
    wait(lambda: settled(window))
    window.table.edit_name(0)
    assert not editing(window)
    type_name(window, 1, "x")
    run(window)
    window.table.edit_name(0)
    assert not editing(window)


# ---- 删除、重名、拍摄时间 ----


def test_removing_shows_only_the_needed_field(window, folder):
    make(folder, "图 (1).jpg", "图 (2).jpg")
    load(window, folder)
    window.simple.tasks.set_value("remove")
    inputs = window.simple.inputs["remove"]
    assert inputs["removed_text"].isVisible() and not inputs["count"].isVisible()
    inputs["removal"].set_value("start")
    assert not inputs["removed_text"].isVisible() and inputs["count"].isVisible()
    assert names(window) == [" (1).jpg", " (2).jpg"]
    inputs["removal"].set_value("end")
    assert names(window) == ["图 (1.jpg", "图 (2.jpg"]
    inputs["removal"].set_value("brackets")
    assert not inputs["removed_text"].isVisible() and not inputs["count"].isVisible()
    assert names(window) == ["图.jpg", "图.jpg"]
    # 简单模式里也能解决重名
    assert window.number_clashes.isVisible()
    window.number_clashes.click()
    assert names(window) == ["图.jpg", "图 (2).jpg"]
    assert window.number_clashes.isVisible() and not window.problems.isVisible()
    run(window)
    assert contents(folder) == {"图.jpg": "图 (1).jpg", "图 (2).jpg": "图 (2).jpg"}
    assert not window.number_clashes.isChecked() and not window.number_clashes.isVisible()


def test_photo_dates_are_read_only_when_needed(window, folder, monkeypatch):
    make(folder, "a.jpg", "b.txt")
    opened = []

    def fake(where, name):
        opened.append(name)
        return datetime(2024, 5, 1) if name == "a.jpg" else None

    monkeypatch.setattr(main_window, "taken_time", fake)
    load(window, folder)
    window.simple.tasks.set_value("date")
    wait(lambda: settled(window))
    assert opened == []
    window.simple.inputs["date"]["date_source"].set_value(DateSource.TAKEN)
    assert names(window) == ["2024-05-01_a.jpg", "b.txt"]
    assert "没有拍摄时间" in cell(window, 1, STATUS)
    window.simple.inputs["date"]["position"].set_value(Position.END)
    assert names(window)[0] == "a_2024-05-01.jpg"
    assert opened == ["a.jpg", "b.txt"]  # 读过的不再重复读


def test_reading_photo_dates_can_be_stopped(window, folder, monkeypatch):
    make(folder, *(f"{i}.jpg" for i in range(200)))
    monkeypatch.setattr(main_window, "taken_time", lambda *_: time.sleep(0.02))
    load(window, folder)
    window.simple.tasks.set_value("date")
    window.simple.inputs["date"]["date_source"].set_value(DateSource.TAKEN)
    wait(lambda: window.pages.currentIndex() == Page.BUSY)
    assert "拍摄时间" in window.busy_label.text() and not window.run_button.isEnabled()
    window.stop_button.click()
    wait(lambda: not window._scanning)
    assert window.pages.currentIndex() == Page.MESSAGE
    # 换一件不需要读照片的事就能继续
    window.simple.tasks.set_value("number")
    wait(lambda: settled(window))
    assert window.pages.currentIndex() == Page.TABLE and len(window.plan.ready) == 200


# ---- 常用方案 ----


def preset(window, text):
    window.rules._fill_preset_menu()
    actions = {a.text(): a for a in window.rules.preset_button.menu().actions()}
    return actions.get(text)


def test_save_and_reuse_a_preset(advanced, folder, monkeypatch):
    make(folder, "a")
    load(advanced, folder)
    assert not preset(advanced, "保存当前规则…").isEnabled()
    advanced.rules.add_rules([AddText(text="x"), AddNumber(digits=2)])
    expected = names(advanced)
    monkeypatch.setattr(rule_panel, "ask_text", lambda *_: "照片 & 视频")
    preset(advanced, "保存当前规则…").trigger()
    assert "照片 & 视频" in advanced.message_bar.title.text()
    advanced.rules.clear()
    advanced.rules.add_rules([RemoveChars()])
    preset(advanced, "照片 && 视频").trigger()  # 换成方案里的规则，而不是叠加
    assert len(advanced.rules.cards) == 2 and names(advanced) == expected

    # 同名时先问；不同意就保持原样
    advanced.rules.clear()
    advanced.rules.add_rules([ChangeCase()])
    seen = []
    monkeypatch.setattr(rule_panel, "ask", lambda *a: seen.append(a) or False)
    advanced.rules.save_recipe()
    assert seen and len(advanced.rules.recipes.load()["照片 & 视频"]) == 2
    advanced.rules.delete_recipe("照片 & 视频")
    assert preset(advanced, "照片 && 视频") is None


def test_damaged_presets_are_reported(advanced, folder, monkeypatch):
    make(folder, "a")
    load(advanced, folder)
    path = advanced.rules.recipes.path
    path.write_text("{", encoding="utf-8")
    advanced.rules.add_rules([RemoveBrackets()])
    monkeypatch.setattr(rule_panel, "ask_text", lambda *_: "x")
    advanced.rules.save_recipe()
    assert advanced.message_bar.title.text() == "无法更新方案"
    assert path.read_text(encoding="utf-8") == "{"


@pytest.mark.parametrize(
    ("old", "new", "removed"),
    [
        ("图 (1).jpg", "图.jpg", [" (1)"]),
        ("[组] 第1集 [HD].mkv", "第1集.mkv", ["[组] ", " [HD]"]),
        ("abc.jpg", "bc.jpg", ["a"]),
        ("abc.jpg", "xbc.jpg", []),
        ("a b.jpg", "ab.png", []),
    ],
)
def test_removed_parts_are_marked_on_the_old_name(old, new, removed):
    assert [old[start:end] for start, end in removed_ranges(old, new)] == removed
