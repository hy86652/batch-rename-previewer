import getpass
import json
import os
import random
import subprocess
import sys
import textwrap

import pytest

from conftest import contents, make, plan_for
from rename_previewer.core import fs
from rename_previewer.core.executor import (
    HistoryUnavailable,
    Outcome,
    build_undo_plan,
    dismiss,
    recover,
    run_plan,
    run_undo,
)
from rename_previewer.core.history import HistoryStore, Journal, load_record
from rename_previewer.core.planner import Plan, PlanItem, Status, find_conflicts
from rename_previewer.core.rules import AddNumber, AddText, CaseStyle, ChangeCase, Position

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="仅 Windows")


def plan_of(folder, mapping):
    return Plan([PlanItem(str(folder), a, b, Status.READY) for a, b in mapping.items()])


def outcomes(result):
    return {item.old_name: item.outcome for item in result.items}


def undo_latest(store):
    record, moves = store.latest_undoable()
    return run_undo(record, build_undo_plan(moves), store)


def test_rename_and_undo(folder, store):
    make(folder, "a.txt", "b.txt", "子/c.txt")
    before = contents(folder)
    result = run_plan(plan_for(folder, AddNumber(), recursive=True), store)
    assert result.count(Outcome.SUCCESS) == 3
    assert set(contents(folder)) == {"001_a.txt", "002_b.txt", "子/003_c.txt"}

    assert undo_latest(store).count(Outcome.SUCCESS) == 3
    assert contents(folder) == before
    assert store.latest_undoable() is None
    assert store.unfinished() == []


def test_only_the_latest_batch_can_be_undone(folder, store):
    make(folder, "a.txt")
    run_plan(plan_for(folder, AddText(text="1")), store)
    run_plan(plan_for(folder, AddText(text="2")), store)
    undo_latest(store)
    assert set(contents(folder)) == {"1a.txt"}
    assert store.latest_undoable() is None


def test_batch_without_success_does_not_replace_the_undo(folder, store):
    make(folder, "a.txt")
    run_plan(plan_for(folder, AddText(text="1")), store)

    def fail(*_):
        raise PermissionError(13, "x")

    run_plan(plan_for(folder, AddText(text="2")), store, rename=fail)
    undo_latest(store)
    assert set(contents(folder)) == {"a.txt"}


def test_case_only_rename_and_undo(folder, store):
    make(folder, "Photo.txt")
    run_plan(plan_for(folder, ChangeCase(style=CaseStyle.UPPER)), store)
    assert os.listdir(folder) == ["PHOTO.txt"]
    undo_latest(store)
    assert os.listdir(folder) == ["Photo.txt"]


def test_shift_chain(folder, store):
    make(folder, "a", "ab", "abb")
    run_plan(plan_for(folder, AddText(text="b", position=Position.END)), store)
    assert contents(folder) == {"ab": "a", "abb": "ab", "abbb": "abb"}
    undo_latest(store)
    assert contents(folder) == {"a": "a", "ab": "ab", "abb": "abb"}


def test_swap_and_cycles(folder, store):
    make(folder, "a", "b", "x", "y", "z", "free")
    mapping = {"a": "b", "b": "a", "x": "y", "y": "z", "z": "X", "free": "new"}
    result = run_plan(plan_of(folder, mapping), store)
    assert result.count(Outcome.SUCCESS) == 6
    assert contents(folder) == {new: old for old, new in mapping.items()}
    undo_latest(store)
    assert contents(folder) == {name: name for name in mapping}


@pytest.mark.parametrize("seed", range(40))
def test_random_batches_never_lose_a_file(folder, store, seed):
    """随机的改名（含连锁、循环、大小写、随机失败）：结果必须与报告完全一致。"""
    rng = random.Random(seed)
    names = [f"{c}{n}" for c in "abc" for n in range(4)]
    make(folder, *names)
    pool = names + [n.upper() for n in names] + ["p", "q", "r"]
    mapping = {n: rng.choice(pool) for n in names if rng.random() < 0.8}
    if seed % 2:  # 一半用纯排列，保证循环足够多
        shuffled = names[:]
        rng.shuffle(shuffled)
        mapping = dict(zip(names, shuffled, strict=True))
    mapping = {a: b for a, b in mapping.items() if a != b}
    plan = plan_of(folder, mapping)
    conflicts = find_conflicts(
        {i: item.move for i, item in enumerate(plan.items)}, {str(folder): set(names)}
    )
    for i in conflicts:
        plan.items[i].status = Status.BLOCKED

    def flaky(where, old, new):
        # 只让正向步骤失败；回退失败由专门的测试覆盖
        if rng.random() < 0.1 and mapping.get(old) == new:
            raise PermissionError(13, "模拟失败")
        fs.rename_no_replace(where, old, new)

    result = run_plan(plan, store, rename=flaky)
    expected = {n: n for n in names}
    for item in result.items:
        if item.outcome == Outcome.SUCCESS:
            del expected[item.old_name]
    for item in result.items:
        if item.outcome == Outcome.SUCCESS:
            assert item.new_name not in expected
            expected[item.new_name] = item.old_name
    assert contents(folder) == expected
    assert store.unfinished() == []

    if store.latest_undoable():
        undone = undo_latest(store)
        assert undone.count(Outcome.FAILED) == undone.count(Outcome.SKIPPED) == 0
    assert contents(folder) == {n: n for n in names}


def test_never_overwrites_a_file_that_appeared_after_preview(folder, store):
    make(folder, "a.txt", "b.txt")
    plan = plan_for(folder, AddText(text="x"))
    make(folder, "xa.txt")
    attempted = []

    def spy(where, old, new):
        attempted.append(old)
        fs.rename_no_replace(where, old, new)

    result = run_plan(plan, store, rename=spy)
    assert outcomes(result) == {"a.txt": Outcome.FAILED, "b.txt": Outcome.SUCCESS}
    assert contents(folder)["xa.txt"] == "xa.txt"
    # 执行前的复查就应该拦下，而不是等到系统报错
    assert attempted == ["b.txt"]
    assert "预览之后" in str(result.items[0].message)


def test_rename_primitive_refuses_overwrite_and_paths(folder):
    make(folder, "a", "b", "子/c")
    with pytest.raises(FileExistsError):
        fs.rename_no_replace(str(folder), "a", "b")
    for bad in ("子/a", "子\\a", "..", ""):
        with pytest.raises(OSError):
            fs.rename_no_replace(str(folder), "a", bad)
    assert contents(folder) == {"a": "a", "b": "b", "子/c": "子/c"}


def test_vanished_file_does_not_stop_the_others(folder, store):
    make(folder, "a.txt", "b.txt")
    plan = plan_for(folder, AddText(text="x"))
    (folder / "a.txt").unlink()
    assert outcomes(run_plan(plan, store)) == {"a.txt": Outcome.FAILED, "b.txt": Outcome.SUCCESS}


def test_skipped_items_are_reported_with_reason(folder, store):
    make(folder, "a.txt", "b.txt")
    plan = plan_for(folder, AddText(text="x"), excluded={(str(folder), "a.txt")})
    result = run_plan(plan, store)
    assert result.items[0].outcome == Outcome.SKIPPED
    assert "取消" in str(result.items[0].message)


@windows_only
def test_file_in_use(folder, store):
    make(folder, "a.txt", "b.txt")
    with open(folder / "a.txt"):
        result = run_plan(plan_for(folder, AddText(text="x")), store)
    assert outcomes(result) == {"a.txt": Outcome.FAILED, "b.txt": Outcome.SUCCESS}
    assert "正被其他程序使用" in str(result.items[0].message)
    assert set(contents(folder)) == {"a.txt", "xb.txt"}


@windows_only
def test_file_in_use_inside_a_swap_restores_the_group(folder, store):
    make(folder, "a", "b", "c")
    with open(folder / "c"):
        result = run_plan(plan_of(folder, {"a": "b", "b": "c", "c": "a"}), store)
    assert result.count(Outcome.FAILED) == 3
    assert contents(folder) == {"a": "a", "b": "b", "c": "c"}
    assert not result.needs_recovery


@windows_only
def test_permission_denied(folder, store):
    make(folder, "a.txt")
    user = getpass.getuser()
    # 去掉删除权限：文件本身的 DE 和文件夹的 DC 都要拒绝
    subprocess.run(
        ["icacls", folder / "a.txt", "/deny", f"{user}:(DE)"], check=True, capture_output=True
    )
    subprocess.run(["icacls", folder, "/deny", f"{user}:(DC)"], check=True, capture_output=True)
    try:
        result = run_plan(plan_for(folder, AddText(text="x")), store)
    finally:
        subprocess.run(["icacls", folder, "/reset", "/T"], check=True, capture_output=True)
    assert result.items[0].outcome == Outcome.FAILED
    assert "没有权限" in str(result.items[0].message)
    assert set(contents(folder)) == {"a.txt"}


@windows_only
def test_long_existing_path_can_be_shortened(folder, store):
    deep = folder / ("d" * 120) / ("e" * 120)
    os.makedirs(fs.system_path(str(deep)))
    name = "很长的名称" * 10 + ".txt"
    with open(os.path.join(fs.system_path(str(deep)), name), "w") as stream:
        stream.write("x")
    assert len(str(deep / name)) > 260
    from rename_previewer.core.rules import RemoveChars

    result = run_plan(plan_for(folder, RemoveChars(count=45), recursive=True), store)
    assert result.count(Outcome.SUCCESS) == 1
    assert fs.list_names(str(deep)) == {"很长的名称.txt"}


@windows_only
def test_name_with_trailing_dot_can_be_fixed(folder, store):
    with open(os.path.join(fs.system_path(str(folder)), "坏名."), "w") as stream:
        stream.write("x")
    run_plan(plan_of(folder, {"坏名.": "好名"}), store)
    assert os.listdir(folder) == ["好名"]
    undo_latest(store)
    assert fs.list_names(str(folder)) == {"坏名."}


def test_stop_keeps_the_rest_and_can_be_undone(folder, store):
    make(folder, "a", "b", "c")
    done = []
    result = run_plan(
        plan_for(folder, AddText(text="x")),
        store,
        should_stop=lambda: len(done) >= 1,
        on_progress=lambda n, total: done.append(n),
    )
    assert result.stopped
    assert (result.count(Outcome.SUCCESS), result.count(Outcome.SKIPPED)) == (1, 2)
    undo_latest(store)
    assert contents(folder) == {"a": "a", "b": "b", "c": "c"}


def test_undo_checks_conflicts_and_missing_files(folder, store):
    make(folder, "a.txt", "b.txt", "c.txt")
    run_plan(plan_for(folder, AddText(text="x")), store)
    make(folder, "a.txt")  # 原名被新文件占用
    (folder / "xb.txt").unlink()
    record, moves = store.latest_undoable()
    plan = build_undo_plan(moves)
    assert [i.status for i in plan.items] == [Status.BLOCKED, Status.BLOCKED, Status.READY]
    run_undo(record, plan, store)
    assert contents(folder) == {"a.txt": "a.txt", "xa.txt": "a.txt", "c.txt": "c.txt"}

    # 解决冲突后，剩下的还能继续撤销
    (folder / "a.txt").unlink()
    record, moves = store.latest_undoable()
    assert {m.new for m in moves} == {"xa.txt", "xb.txt"}
    run_undo(record, build_undo_plan(moves), store)
    assert contents(folder) == {"a.txt": "a.txt", "c.txt": "c.txt"}


def test_nothing_is_renamed_when_history_cannot_be_saved(folder, tmp_path):
    make(folder, "a.txt")
    (tmp_path / "挡路").write_text("")
    with pytest.raises(HistoryUnavailable):
        run_plan(plan_for(folder, AddText(text="x")), HistoryStore(tmp_path / "挡路" / "h"))
    assert set(contents(folder)) == {"a.txt"}


@pytest.mark.parametrize("good_writes", range(8))
def test_disk_full_while_logging_stops_safely(folder, store, monkeypatch, good_writes):
    """日志写到一半磁盘满了：停止，不留下临时名称，报告与实际一致。"""
    make(folder, "a", "b", "c")
    original, count = Journal.append, [0]

    def limited(self, event, sync=False):
        count[0] += 1
        if count[0] > good_writes + 1:
            raise OSError(28, "No space left")
        original(self, event, sync)

    monkeypatch.setattr(Journal, "append", limited)
    result = run_plan(plan_of(folder, {"a": "b", "b": "a", "c": "d"}), store)
    expected = {
        (i.new_name if i.outcome == Outcome.SUCCESS else i.old_name): i.old_name
        for i in result.items
    }
    assert contents(folder) == expected


def test_history_contains_only_paths_names_and_times(folder, store):
    make(folder, "a.txt")
    (folder / "a.txt").write_text("机密内容", encoding="utf-8")
    run_plan(plan_for(folder, AddText(text="x")), store)
    [path] = store.folder.iterdir()
    lines = [json.loads(line) for line in path.read_text().splitlines()]
    assert set(lines[0]) == {"version", "kind", "created", "undo_of", "moves"}
    assert lines[0]["moves"] == [[str(folder), "a.txt", "xa.txt"]]
    assert "机密内容" not in json.dumps(lines, ensure_ascii=False)


def test_corrupt_or_tampered_history_is_ignored(folder, store):
    make(folder, "a.txt")
    run_plan(plan_for(folder, AddText(text="x")), store)
    [good] = store.folder.iterdir()
    text = good.read_text()
    (store.folder / "99999999-rename.jsonl").write_text("{坏的", encoding="utf-8")
    evil = text.replace('"a.txt"', '"..\\\\evil.txt"')
    assert evil != text
    (store.folder / "99999998-rename.jsonl").write_text(evil)
    assert load_record(store.folder / "99999998-rename.jsonl") is None
    assert store.latest_undoable()[0].path == good


CRASH = """
import os, sys
from rename_previewer.core import fs
from rename_previewer.core.executor import run_plan
from rename_previewer.core.history import HistoryStore
from rename_previewer.core.planner import Plan, PlanItem, Status

folder, crash_at, after = sys.argv[1], int(sys.argv[2]), sys.argv[3] == "after"
count = 0

def crashing(where, old, new):
    global count
    count += 1
    if count == crash_at and not after:
        os._exit(9)
    fs.rename_no_replace(where, old, new)
    if count == crash_at:
        os._exit(9)

mapping = {"free": "new", "a": "b", "b": "c", "c": "a"}
plan = Plan([PlanItem(folder, a, b, Status.READY) for a, b in mapping.items()])
run_plan(plan, HistoryStore(), rename=crashing)
"""


@pytest.mark.parametrize("when", ["before", "after"])
@pytest.mark.parametrize("crash_at", range(1, 6))
def test_killed_process_can_be_recovered(folder, store, crash_at, when):
    """第 1 步是普通改名，第 2–5 步是三个文件循环互换；进程在每一步的前后被强行结束。"""
    make(folder, "free", "a", "b", "c")
    code = textwrap.dedent(CRASH)
    done = subprocess.run([sys.executable, "-c", code, str(folder), str(crash_at), when])
    assert done.returncode == 9
    assert sorted(contents(folder).values()) == ["a", "b", "c", "free"]

    [record] = store.unfinished()
    if record.stranded:
        assert recover(record, store) == []
    else:
        dismiss(record, store)
    assert store.unfinished() == []
    assert not [n for n in contents(folder) if n.startswith("改名未完成")]

    if store.latest_undoable():
        undo_latest(store)
    assert contents(folder) == {n: n for n in ("free", "a", "b", "c")}


def test_failed_rollback_is_reported_and_recoverable(folder, store):
    make(folder, "a", "b")
    calls = [0]

    def broken(where, old, new):
        calls[0] += 1
        if calls[0] >= 2:
            raise PermissionError(13, "x")
        fs.rename_no_replace(where, old, new)

    result = run_plan(plan_of(folder, {"a": "b", "b": "a"}), store, rename=broken)
    assert result.needs_recovery
    assert "现在的名称" in str(result.items[0].message)
    [record] = store.unfinished()
    assert recover(record, store) == []
    assert contents(folder) == {"a": "a", "b": "b"}
