"""操作日志：改名前先写下计划，每一步前后各记一行。

用途有两个：撤销最近一次改名；程序意外中断后，弄清每个文件现在叫什么。
日志只含文件夹路径、旧名称、新名称和时间，不含文件内容，也从不自动删除。

格式为每行一个 JSON。第一行是完整计划，之后是事件：
  {"e": "begin", "i": 3, "from": "a.txt", "to": "b.txt"}   即将改名
  {"e": "done"} / {"e": "fail"}                            上一个 begin 的结果
  {"e": "finish"}                                          整批正常结束
互换名称的步骤带有 "g"（组号）；回退步骤另带 "back": true。
"""

from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, TextIO

from .fs import list_names
from .names import is_plain_name
from .planner import Move

RENAME = "rename"
UNDO = "undo"
_VERSION = 1


def default_history_dir() -> Path:
    if override := os.environ.get("RENAME_PREVIEWER_DATA_DIR"):
        return Path(override) / "history"
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local" / "state")
    return base / "BatchRenamePreviewer" / "history"


class Journal:
    """一份正在写入的日志。"""

    def __init__(self, path: Path, stream: TextIO) -> None:
        self.path = path
        self._stream = stream

    def append(self, event: dict[str, Any], sync: bool = False) -> None:
        # 用 ASCII 转义写出，含有特殊字符（如不成对的代理项）的文件名也不会出错
        self._stream.write(json.dumps(event) + "\n")
        self._stream.flush()
        if sync:
            os.fsync(self._stream.fileno())

    def close(self) -> None:
        self._stream.close()


@dataclass
class Record:
    """从磁盘读回的一次操作。"""

    path: Path
    kind: str
    created: datetime
    undo_of: str | None
    moves: list[Move]
    current: list[str]  # 每个文件最后已知的名称
    finished: bool = False
    # 互换名称的各组中，已完成且尚未回退的步骤：(文件编号, 改前, 改后)
    groups: dict[int, list[tuple[int, str, str]]] = field(default_factory=dict)
    # 最后一步只有 begin 没有结果时，根据磁盘现状推断出的结果，恢复时补写进日志
    settled: dict[str, Any] | None = None

    @property
    def id(self) -> str:
        return self.path.stem

    @property
    def succeeded(self) -> list[Move]:
        return [m for m, name in zip(self.moves, self.current, strict=True) if name == m.new]

    @property
    def stranded(self) -> list[int]:
        """停留在临时名称上的文件编号。"""
        return [
            i
            for i, (m, name) in enumerate(zip(self.moves, self.current, strict=True))
            if name not in (m.old, m.new)
        ]

    def recovery_steps(self) -> list[tuple[int, int, Move]]:
        """按执行顺序返回 (组号, 文件编号, 改名)，照做即可让停在临时名称的文件回到原名。"""
        stranded = set(self.stranded)
        return [
            (group, i, Move(self.moves[i].folder, after, before))
            for group, steps in self.groups.items()
            if any(i in stranded for i, _, _ in steps)
            for i, before, after in reversed(steps)
        ]


class HistoryStore:
    def __init__(self, folder: Path | None = None) -> None:
        self.folder = folder or default_history_dir()

    def start(self, kind: str, moves: Sequence[Move], undo_of: str | None = None) -> Journal:
        """写下完整计划并确保落盘。失败时抛出 OSError，此时还没有改动任何用户文件。"""
        self.folder.mkdir(parents=True, exist_ok=True)
        now = datetime.now()
        path = self.folder / f"{now:%Y%m%d-%H%M%S-%f}-{kind}.jsonl"
        journal = Journal(path, open(path, "x", encoding="ascii"))  # noqa: SIM115
        try:
            journal.append(
                {
                    "version": _VERSION,
                    "kind": kind,
                    "created": now.isoformat(timespec="seconds"),
                    "undo_of": undo_of,
                    "moves": [[m.folder, m.old, m.new] for m in moves],
                },
                sync=True,
            )
        except OSError:
            journal.close()
            raise
        return journal

    def reopen(self, record: Record) -> Journal:
        # 断电可能留下半行，先换行，避免新事件接在残行后面
        stream = open(record.path, "a", encoding="ascii")  # noqa: SIM115
        stream.write("\n")
        journal = Journal(record.path, stream)
        if record.settled:
            journal.append(record.settled)
        return journal

    def _paths(self) -> list[Path]:
        return sorted(self.folder.glob("*.jsonl"), reverse=True) if self.folder.is_dir() else []

    def records(self) -> Iterable[Record]:
        """从新到旧；损坏到无法读取的日志会被略过，但不会被删除。"""
        for path in self._paths():
            if record := load_record(path):
                yield record

    def latest_undoable(self) -> tuple[Record, list[Move]] | None:
        """最近一次有成功项的改名，以及其中还没撤销的部分；没有可撤销的则返回 None。"""
        undone: defaultdict[str | None, set[Move]] = defaultdict(set)
        for record in self.records():
            if record.kind == UNDO:
                undone[record.undo_of].update(
                    Move(m.folder, m.new, m.old) for m in record.succeeded
                )
            elif record.succeeded:
                remaining = [m for m in record.succeeded if m not in undone[record.id]]
                return (record, remaining) if remaining else None
        return None

    def unfinished(self) -> list[Record]:
        return [record for record in self.records() if not record.finished]


def load_record(path: Path) -> Record | None:
    try:
        lines = path.read_text(encoding="ascii").splitlines()
        header = json.loads(lines[0])
        if header["version"] != _VERSION or header["kind"] not in (RENAME, UNDO):
            return None
        moves = [Move(*map(str, row)) for row in header["moves"]]
        if not all(is_plain_name(m.old) and is_plain_name(m.new) for m in moves):
            return None
        record = Record(
            path,
            header["kind"],
            datetime.fromisoformat(header["created"]),
            header["undo_of"],
            moves,
            [m.old for m in moves],
        )
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None

    begun: dict[str, Any] | None = None
    for line in lines[1:]:
        try:
            event = json.loads(line)
        except ValueError:
            continue  # 断电时可能留下半行
        match event.get("e"):
            case "begin":
                begun = event
            case "done" if begun:
                _apply(record, begun)
                begun = None
            case "fail":
                begun = None
            case "finish":
                record.finished = True
    if begun:
        happened = _happened(record, begun)
        record.settled = {"e": "done" if happened else "fail"}
        if happened:
            _apply(record, begun)
    return record


def _apply(record: Record, event: dict[str, Any]) -> None:
    index = event["i"]
    record.current[index] = event["to"]
    if "g" in event:
        steps = record.groups.setdefault(event["g"], [])
        if event.get("back"):
            steps.pop()
        else:
            steps.append((index, event["from"], event["to"]))


def _happened(record: Record, event: dict[str, Any]) -> bool:
    try:
        names = list_names(record.moves[event["i"]].folder)
    except OSError:
        return False
    return event["to"] in names and event["from"] not in names
