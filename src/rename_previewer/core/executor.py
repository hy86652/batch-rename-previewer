"""执行改名、撤销与中断恢复。

顺序策略：
- 目标名称空着的文件直接改名，不经过临时名称。
- 1→2、2→3 这样的连锁，从末端开始改，让出名称后再改前一个。
- 互换或循环（a→b、b→a），先把一个文件改成临时名称。任何一步失败，整组回退到原名。
"""

from __future__ import annotations

import secrets
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from ..i18n import Text, t, tr
from . import fs
from .errors import explain
from .history import RENAME, UNDO, HistoryStore, Journal, Record
from .names import name_key, split_name
from .planner import Move, Plan, PlanItem, Status, find_conflicts


class Outcome(StrEnum):
    SUCCESS = "success"
    SKIPPED = "skipped"
    FAILED = "failed"


@dataclass(slots=True)
class ResultItem:
    folder: str
    old_name: str
    new_name: str
    outcome: Outcome
    message: Text | str = ""


@dataclass
class BatchResult:
    items: list[ResultItem] = field(default_factory=list)
    stopped: bool = False
    needs_recovery: bool = False

    def count(self, outcome: Outcome) -> int:
        return sum(item.outcome == outcome for item in self.items)


class HistoryUnavailable(Exception):
    """无法保存撤销记录，因此没有开始改名。"""


STOPPED_MESSAGE = t("run.stopped")
JOURNAL_MESSAGE = t("run.journal")

Progress = Callable[[int, int], None]
Rename = Callable[[str, str, str], None]


def run_plan(
    plan: Plan,
    store: HistoryStore,
    kind: str = RENAME,
    undo_of: str | None = None,
    should_stop: Callable[[], bool] = lambda: False,
    on_progress: Progress = lambda done, total: None,
    rename: Rename | None = None,
) -> BatchResult:
    """只执行预览中标为“将改名”的项目，其余原样列为跳过。"""
    ready = [(i, item) for i, item in enumerate(plan.items) if item.status == Status.READY]
    batch = _Batch(
        [item.move for _, item in ready], store, should_stop, on_progress, rename or _rename
    )
    batch.run(kind, undo_of)

    result = BatchResult(stopped=batch.stopped, needs_recovery=batch.needs_recovery)
    done = {i: batch.outcomes[n] for n, (i, _) in enumerate(ready)}
    for i, item in enumerate(plan.items):
        outcome, message = done.get(i, (Outcome.SKIPPED, item.message))
        result.items.append(ResultItem(item.folder, item.old_name, item.new_name, outcome, message))
    return result


def _rename(folder: str, old: str, new: str) -> None:
    fs.rename_no_replace(folder, old, new)


class _Batch:
    def __init__(
        self,
        moves: Sequence[Move],
        store: HistoryStore,
        should_stop: Callable[[], bool],
        on_progress: Progress,
        rename: Rename,
    ) -> None:
        self.moves = list(moves)
        self.store = store
        self.should_stop = should_stop
        self.on_progress = on_progress
        self.rename = rename
        self.outcomes: dict[int, tuple[Outcome, Text | str]] = {}
        self.stopped = False
        self.needs_recovery = False
        self.journal: Journal | None = None
        self.journal_broken = False
        self.slots: dict[int, int] = {}  # 本批编号 → 日志里的编号

    def run(self, kind: str, undo_of: str | None) -> None:
        self._recheck()
        active = [i for i in range(len(self.moves)) if i not in self.outcomes]
        if not active:
            return
        self.slots = {index: slot for slot, index in enumerate(active)}
        try:
            self.journal = self.store.start(kind, [self.moves[i] for i in active], undo_of)
        except OSError as error:
            raise HistoryUnavailable(explain(error)) from error

        try:
            chains, cycles = _order(self.moves, active)
            for chain in chains:
                self._run_chain(chain)
            for group, cycle in enumerate(cycles):
                self._run_cycle(group, cycle)
            if not self.needs_recovery and not self.journal_broken:
                self._log({"e": "finish"}, sync=True)
        finally:
            self.journal.close()

    def _recheck(self) -> None:
        """预览之后磁盘可能有变化，开始前用最新的文件夹内容再查一遍。"""
        occupied: dict[str, set[str]] = {}
        for i, move in enumerate(self.moves):
            if move.folder not in occupied:
                try:
                    occupied[move.folder] = fs.list_names(move.folder)
                except OSError as error:
                    reason = t("run.folder_unreadable", reason=explain(error))
                    self.outcomes.update(
                        (n, (Outcome.FAILED, reason))
                        for n, other in enumerate(self.moves)
                        if other.folder == move.folder
                    )
                    occupied[move.folder] = set()
            if i not in self.outcomes and move.old not in occupied[move.folder]:
                self.outcomes[i] = (
                    Outcome.FAILED,
                    t("run.vanished"),
                )
        remaining = {i: m for i, m in enumerate(self.moves) if i not in self.outcomes}
        for i, reason in find_conflicts(remaining, occupied).items():
            self.outcomes[i] = (Outcome.FAILED, t("run.changed", reason=reason))

    def _finish_item(self, index: int, outcome: Outcome, message: Text | str = "") -> None:
        self.outcomes[index] = (outcome, message)
        self.on_progress(len(self.outcomes), len(self.moves))

    def _halted(self) -> Text | None:
        if self.journal_broken:
            return JOURNAL_MESSAGE
        if self.stopped or self.should_stop():
            self.stopped = True
            return STOPPED_MESSAGE
        return None

    def _run_chain(self, chain: list[int]) -> None:
        for position, index in enumerate(chain):
            if reason := self._halted():
                for i in chain[position:]:
                    self._finish_item(i, Outcome.SKIPPED, reason)
                return
            move = self.moves[index]
            error = self._step(index, move.old, move.new)
            if error is None:
                self._finish_item(index, Outcome.SUCCESS)
                continue
            if self.journal_broken:
                for i in chain[position:]:
                    self._finish_item(i, Outcome.SKIPPED, error)
                return
            self._finish_item(index, Outcome.FAILED, error)
            for i in chain[position + 1 :]:
                self._finish_item(
                    i,
                    Outcome.FAILED,
                    t("run.chain_blocked", name=move.old),
                )
            return

    def _run_cycle(self, group: int, cycle: list[int]) -> None:
        """cycle 中每个文件的目标，正是前一个文件的原名；第一个的目标是最后一个的原名。"""
        if reason := self._halted():
            for i in cycle:
                self._finish_item(i, Outcome.SKIPPED, reason)
            return
        first = cycle[0]
        temporary = _temporary_name(self.moves[first].old)
        steps = [(first, self.moves[first].old, temporary)]
        steps += [(i, self.moves[i].old, self.moves[i].new) for i in cycle[1:]]
        steps.append((first, temporary, self.moves[first].new))

        done: list[tuple[int, str, str]] = []
        for index, old, new in steps:
            error = self._step(index, old, new, group)
            if error is None:
                done.append((index, old, new))
                continue
            culprit = self.moves[index].old
            stuck = self._roll_back(group, done)
            outcome = Outcome.SKIPPED if self.journal_broken else Outcome.FAILED
            for i in cycle:
                if i in stuck:
                    self._finish_item(
                        i,
                        Outcome.FAILED,
                        t("run.swap_stuck", name=stuck[i]),
                    )
                elif i == index:
                    self._finish_item(i, outcome, error)
                else:
                    self._finish_item(
                        i,
                        outcome,
                        t("run.swap_reverted", name=culprit),
                    )
            return
        for i in cycle:
            self._finish_item(i, Outcome.SUCCESS)

    def _roll_back(self, group: int, done: list[tuple[int, str, str]]) -> dict[int, str]:
        """反向撤回已完成的步骤。返回没能恢复的文件及其现在的名称。"""
        while done:
            index, old, new = done[-1]
            if self._step(index, new, old, group, back=True) is not None:
                self.needs_recovery = True
                return {i: name for i, _, name in done}
            done.pop()
        return {}

    def _step(
        self, index: int, old: str, new: str, group: int | None = None, back: bool = False
    ) -> Text | None:
        """执行一次改名并记入日志。成功返回 None，否则返回原因。"""
        event = {"e": "begin", "i": self.slots[index], "from": old, "to": new}
        if group is not None:
            event["g"] = group
        if back:
            event["back"] = True
        # 涉及临时名称的步骤要确保日志先落盘，断电后才能找回原名
        if not self._log(event, sync=group is not None) and not back:
            return JOURNAL_MESSAGE
        try:
            self.rename(self.moves[index].folder, old, new)
        except OSError as error:
            self._log({"e": "fail"})
            return explain(error)
        except ValueError:
            self._log({"e": "fail"})
            return t("run.unencodable")
        self._log({"e": "done"})
        return None

    def _log(self, event: dict[str, object], sync: bool = False) -> bool:
        if self.journal_broken or self.journal is None:
            return False
        try:
            self.journal.append(event, sync)
        except OSError:
            self.journal_broken = True
        return not self.journal_broken


def _temporary_name(original: str) -> str:
    stem, ext = split_name(original)
    return f"{tr('run.temporary')}_{secrets.token_hex(3)}_{stem[:60]}{ext[:20]}".rstrip(" .")


def _order(moves: Sequence[Move], active: Sequence[int]) -> tuple[list[list[int]], list[list[int]]]:
    """把改名分成连锁和循环。冲突检查已保证目标互不相同，所以每个文件至多挡住一个别的文件。"""
    owner = {(moves[i].folder, name_key(moves[i].old)): i for i in active}
    waiting: dict[int, int] = {}  # 占用者 → 等它让出名称的文件
    blocked: set[int] = set()
    for i in active:
        holder = owner.get((moves[i].folder, name_key(moves[i].new)))
        if holder is not None and holder != i:
            waiting[holder] = i
            blocked.add(i)

    def follow(start: int) -> list[int]:
        path = [start]
        while (following := waiting.get(path[-1])) is not None and following != start:
            path.append(following)
        return path

    chains = [follow(i) for i in active if i not in blocked]
    seen = {i for chain in chains for i in chain}
    cycles = []
    for i in active:
        if i not in seen:
            cycles.append(follow(i))
            seen.update(cycles[-1])
    return chains, cycles


def build_undo_plan(moves: Sequence[Move]) -> Plan:
    """撤销前的预览：旧名称栏是现在的名称，新名称栏是将恢复的名称。"""
    plan = Plan()
    occupied: dict[str, set[str]] = {}
    unreadable: dict[str, Text] = {}
    for move in moves:
        if move.folder not in occupied:
            try:
                occupied[move.folder] = fs.list_names(move.folder)
            except OSError as error:
                occupied[move.folder] = set()
                unreadable[move.folder] = t("run.folder_unreadable", reason=explain(error))
        item = PlanItem(move.folder, move.new, move.old, Status.READY)
        if move.folder in unreadable:
            item.status, item.message = Status.BLOCKED, unreadable[move.folder]
        elif move.new not in occupied[move.folder]:
            item.status = Status.BLOCKED
            item.message = t("undo.missing")
        plan.items.append(item)
    ready = {i: item.move for i, item in enumerate(plan.items) if item.status == Status.READY}
    for i, reason in find_conflicts(ready, occupied).items():
        plan.items[i].status = Status.BLOCKED
        plan.items[i].message = t("undo.conflict", reason=reason)
    return plan


def run_undo(
    record: Record,
    plan: Plan,
    store: HistoryStore,
    should_stop: Callable[[], bool] = lambda: False,
    on_progress: Progress = lambda done, total: None,
    rename: Rename | None = None,
) -> BatchResult:
    return run_plan(plan, store, UNDO, record.id, should_stop, on_progress, rename)


def recover(record: Record, store: HistoryStore, rename: Rename | None = None) -> list[str]:
    """让停在临时名称上的文件回到原名。返回错误说明；空列表表示全部恢复。

    日志无法写入时抛出 OSError 并立即停止；已完成的步骤都有记录，下次可以接着恢复。
    """
    errors: list[str] = []
    failed_groups: set[int] = set()
    journal = store.reopen(record)
    try:
        for group, index, move in record.recovery_steps():
            if group in failed_groups:
                continue
            journal.append(
                {
                    "e": "begin",
                    "i": index,
                    "from": move.old,
                    "to": move.new,
                    "g": group,
                    "back": True,
                },
                sync=True,
            )
            try:
                (rename or _rename)(move.folder, move.old, move.new)
            except OSError as error:
                journal.append({"e": "fail"})
                errors.append(f"“{move.old}”→“{move.new}”：{explain(error)}")
                failed_groups.add(group)
            else:
                journal.append({"e": "done"})
        if not errors:
            journal.append({"e": "finish"}, sync=True)
    finally:
        journal.close()
    return errors


def dismiss(record: Record, store: HistoryStore) -> None:
    """用户已知晓这次中断：只在日志里标记结束，不改动任何文件。"""
    journal = store.reopen(record)
    try:
        journal.append({"e": "finish"}, sync=True)
    finally:
        journal.close()
