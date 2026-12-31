"""计算预览：每个文件会变成什么名字、能不能改、为什么。只计算，不改动文件。"""

from __future__ import annotations

import os
from collections import Counter, defaultdict, deque
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from ..i18n import Text, t
from .names import name_key, name_problem, path_length_problem, split_name
from .rules import Rule, RuleContext, RuleError, apply_rules
from .scanner import FileEntry


class Status(StrEnum):
    READY = "ready"  # 将改名
    UNCHANGED = "unchanged"  # 新旧名称相同
    EXCLUDED = "excluded"  # 用户取消勾选
    BLOCKED = "blocked"  # 有问题，保留原名


@dataclass(frozen=True, slots=True)
class Move:
    folder: str
    old: str
    new: str


@dataclass(slots=True)
class PlanItem:
    folder: str
    old_name: str
    new_name: str
    status: Status
    message: Text | str = ""
    extension_changed: bool = False
    manual: bool = False  # 新名称是用户亲手输入的，不由规则决定

    @property
    def move(self) -> Move:
        return Move(self.folder, self.old_name, self.new_name)


@dataclass
class Plan:
    items: list[PlanItem] = field(default_factory=list)

    def count(self, status: Status) -> int:
        return sum(item.status == status for item in self.items)

    @property
    def ready(self) -> list[PlanItem]:
        return [item for item in self.items if item.status == Status.READY]

    @property
    def clashes(self) -> int:
        """因为重名而改不成的文件数。加上序号就能解决。"""
        return sum(
            isinstance(item.message, Text) and item.message.key in _CLASHES for item in self.items
        )


_CLASHES = {"plan.occupied", "plan.occupied_case", "plan.duplicate", "plan.duplicate_case"}


def find_conflicts(
    moves: Mapping[int, Move], occupied: Mapping[str, Collection[str]]
) -> dict[int, Text]:
    """找出不能执行的改名，返回 {编号: 原因}。

    一个文件被拦下后会继续占着原来的名称，可能让别的文件也改不成，
    因此用队列把影响一直传递到稳定为止。
    """
    blocked: dict[int, Text] = {}
    by_folder: defaultdict[str, list[int]] = defaultdict(list)
    for index, move in moves.items():
        by_folder[move.folder].append(index)

    for folder, indexes in by_folder.items():
        leaving = {moves[i].old for i in indexes}
        staying: dict[str, str] = {}
        for name in occupied.get(folder, ()):
            if name not in leaving:
                staying[name_key(name)] = name

        claims: defaultdict[str, list[int]] = defaultdict(list)
        for i in indexes:
            claims[name_key(moves[i].new)].append(i)

        queue: deque[int] = deque()

        def block(index: int, reason: Text, queue: deque[int] = queue) -> None:
            if index not in blocked:
                blocked[index] = reason
                queue.append(index)

        for key, claimants in claims.items():
            if key in staying:
                for i in claimants:
                    block(i, _occupied_message(moves[i].new, staying[key]))
            elif len(claimants) > 1:
                exact = Counter(moves[i].new for i in claimants)
                for i in claimants:
                    block(i, _duplicate_message(len(claimants), len(exact) > 1))
        while queue:
            stuck = moves[queue.popleft()].old
            for i in claims.get(name_key(stuck), ()):
                if moves[i].old != stuck:
                    block(i, t("plan.holder_blocked", name=stuck))
    return blocked


def _occupied_message(new: str, existing: str) -> Text:
    if new == existing:
        return t("plan.occupied")
    return t("plan.occupied_case", existing=existing)


def _duplicate_message(count: int, case_only: bool) -> Text:
    return t("plan.duplicate_case" if case_only else "plan.duplicate", n=count)


def _modified_time(entry: FileEntry) -> datetime | None:
    if entry.modified is None:
        return None
    try:
        return datetime.fromtimestamp(entry.modified)
    except (OSError, OverflowError, ValueError):
        return None


def build_plan(
    entries: Sequence[FileEntry],
    rules: Iterable[Rule],
    occupied: Mapping[str, Collection[str]],
    excluded: Collection[tuple[str, str]] = (),
    now: datetime | None = None,
    *,
    manual: Mapping[tuple[str, str], str] | None = None,
    taken: Mapping[tuple[str, str], datetime | None] | None = None,
    number_clashes: bool = False,
) -> Plan:
    """manual 是用户亲手输入的新名称，优先于规则；number_clashes 表示重名时自动加 (2)、(3)。"""
    manual, taken = manual or {}, taken or {}
    rules = [rule for rule in rules if rule.enabled]
    now = now or datetime.now()
    plan = Plan()
    folder_counts: Counter[str] = Counter()
    index = 0
    for entry in entries:
        item = PlanItem(entry.folder, entry.name, entry.name, Status.UNCHANGED)
        plan.items.append(item)
        if entry.key in excluded:
            item.status = Status.EXCLUDED
            item.message = t("plan.excluded")
            continue
        ctx = RuleContext(
            index=index,
            folder_index=folder_counts[entry.folder],
            modified=_modified_time(entry),
            taken=taken.get(entry.key),
            now=now,
        )
        index += 1
        folder_counts[entry.folder] += 1
        if entry.key in manual:
            item.manual = True
            name = manual[entry.key]
            _set_new_name(item, name, split_name(name)[0])
        else:
            _apply_to_item(item, rules, ctx)

    if number_clashes:
        _number_clashes(plan, occupied)
    moves = {i: item.move for i, item in enumerate(plan.items) if item.status == Status.READY}
    for i, reason in find_conflicts(moves, occupied).items():
        plan.items[i].status = Status.BLOCKED
        plan.items[i].message = reason
    return plan


def _apply_to_item(item: PlanItem, rules: Sequence[Rule], ctx: RuleContext) -> None:
    try:
        stem, ext = apply_rules(item.old_name, rules, ctx)
    except RuleError as error:
        item.status, item.message = Status.BLOCKED, error.args[0]
        return
    _set_new_name(item, stem + ext, stem)


def _set_new_name(item: PlanItem, name: str, stem: str) -> None:
    """填入新名称，并判断它本身能不能用（不考虑与其他文件的冲突）。"""
    item.new_name, item.message, item.extension_changed = name, "", False
    if item.new_name == item.old_name:
        item.status, item.message = Status.UNCHANGED, t("plan.unchanged")
        return

    old_ext = split_name(item.old_name)[1]
    problem = None
    # 主名被删光后只剩“.jpg”：系统允许，但几乎肯定不是用户想要的
    if not stem.strip() or (old_ext and item.new_name.lower() == old_ext.lower()):
        problem = t("name.only_extension")
    problem = (
        problem
        or name_problem(item.new_name)
        or path_length_problem(item.folder, item.old_name, item.new_name)
    )
    if problem:
        item.status, item.message = Status.BLOCKED, problem
        return
    item.status = Status.READY
    if split_name(item.new_name)[1].lower() != old_ext.lower():
        item.extension_changed = True
        item.message = t("plan.extension")


def _number_clashes(plan: Plan, occupied: Mapping[str, Collection[str]]) -> None:
    """重名的文件从第二个起加上 (2)、(3)……。之后仍会照常检查冲突。"""
    by_folder: defaultdict[str, list[PlanItem]] = defaultdict(list)
    for item in plan.ready:
        by_folder[item.folder].append(item)
    for folder, items in by_folder.items():
        leaving = {item.old_name for item in items}
        used = {name_key(name) for name in occupied.get(folder, ()) if name not in leaving}
        wanted = {name_key(item.new_name) for item in items}
        numbers: defaultdict[str, int] = defaultdict(lambda: 2)
        for item in sorted(items, key=lambda item: not item.manual):  # 亲手输入的优先保持原样
            wish = key = name_key(item.new_name)
            stem, ext = split_name(item.new_name)
            while key in used or (key != wish and key in wanted):
                name = f"{stem} ({numbers[wish]}){ext}"
                numbers[wish] += 1
                key = name_key(name)
            if key != wish:
                _set_new_name(item, name, stem)
            used.add(key)


def location_warning(folder: str) -> Text | None:
    """所选文件夹是系统或程序目录时的提醒。"""
    path = os.path.normcase(os.path.abspath(folder))
    if os.path.dirname(path) == path:
        return t("plan.drive_root")
    for variable in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData"):
        base = os.environ.get(variable)
        if base and (path + os.sep).startswith(os.path.normcase(base).rstrip(os.sep) + os.sep):
            return t("plan.system_folder")
    return None
