"""读取文件夹、筛选与排序。只读，不改动任何文件。"""

from __future__ import annotations

import os
import re
import stat
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from enum import StrEnum

from ..i18n import Text
from .errors import explain
from .fs import system_path
from .names import name_key, natural_key, split_name


@dataclass(frozen=True, slots=True)
class FileEntry:
    folder: str
    name: str
    modified: float | None
    hidden: bool = False

    @property
    def key(self) -> tuple[str, str]:
        return self.folder, self.name


@dataclass
class ScanResult:
    root: str  # 唯一的那个文件夹；来自多个位置时为空串
    entries: list[FileEntry] = field(default_factory=list)
    # 每个文件夹中已被占用的全部名称（含子文件夹和隐藏文件），用于冲突检查
    occupied: dict[str, set[str]] = field(default_factory=dict)
    problems: list[tuple[str, Text]] = field(default_factory=list)
    has_subfolders: bool = False


class FilterMode(StrEnum):
    ALL = "all"
    EXTENSION = "extension"
    KEYWORD = "keyword"


class SortMode(StrEnum):
    NAME = "name"
    OLDEST = "oldest"
    NEWEST = "newest"


class ScanCancelled(Exception):
    pass


def _is_hidden(entry: os.DirEntry[str], info: os.stat_result | None) -> bool:
    if sys.platform != "win32":
        return entry.name.startswith(".")
    flags = stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_SYSTEM
    return info is not None and bool(info.st_file_attributes & flags)


def scan(
    sources: Iterable[str],
    recursive: bool = False,
    should_stop: Callable[[], bool] = lambda: False,
    on_progress: Callable[[int], None] = lambda count: None,
) -> ScanResult:
    """读取用户选择的文件和文件夹。

    只有一个文件夹且打不开时抛出 OSError；其他打不开的位置记录后继续。
    """
    folders: list[str] = []
    wanted: dict[str, list[str]] = {}
    for path in map(os.path.abspath, sources):
        if os.path.isfile(system_path(path)):
            wanted.setdefault(os.path.dirname(path), []).append(os.path.basename(path))
        else:
            folders.append(path)

    result = ScanResult("")
    only = folders[0] if len(folders) == 1 and not wanted else None
    pending = list(reversed(folders))
    while pending:
        folder = pending.pop()
        if folder in result.occupied:
            continue
        try:
            children = _children(folder)
        except OSError as error:
            if folder == only:
                raise
            result.problems.append((folder, explain(error)))
            continue
        result.occupied[folder] = {child.name for child in children}
        for child in children:
            if should_stop():
                raise ScanCancelled
            try:
                # 不进入符号链接或联接点，避免绕圈或跑到所选文件夹之外
                if child.is_dir():
                    if not child.is_symlink() and not child.is_junction():
                        result.has_subfolders = True
                        if recursive:
                            pending.append(os.path.join(folder, child.name))
                    continue
                if not child.is_file():
                    continue
            except OSError as error:
                result.problems.append((os.path.join(folder, child.name), explain(error)))
                continue
            result.entries.append(_entry(folder, child))
        on_progress(len(result.entries))

    for folder, names in wanted.items():
        if folder in result.occupied:
            continue  # 整个文件夹已经读取过，这些文件都在里面了
        try:
            children = _children(folder)
        except OSError as error:
            result.problems.append((folder, explain(error)))
            continue
        result.occupied[folder] = {child.name for child in children}
        keys = {name_key(name) for name in names}
        result.entries += [
            # 用户明确选中的文件，即使是隐藏的也要列出
            replace(_entry(folder, child), hidden=False)
            for child in children
            if name_key(child.name) in keys
        ]
    if only:
        result.root = only
    elif len(result.occupied) == 1:
        result.root = next(iter(result.occupied))
    return result


def _children(folder: str) -> list[os.DirEntry[str]]:
    with os.scandir(system_path(folder)) as iterator:
        return list(iterator)


def _entry(folder: str, child: os.DirEntry[str]) -> FileEntry:
    try:
        info = child.stat(follow_symlinks=False)
    except OSError:
        info = None
    return FileEntry(folder, child.name, info.st_mtime if info else None, _is_hidden(child, info))


def parse_extensions(text: str) -> set[str]:
    """把“jpg, .PNG；gif”这样的输入变成 {".jpg", ".png", ".gif"}。"""
    parts = re.split(r"[\s,，;；、]+", text.lower())
    return {"." + p.lstrip("*").lstrip(".") for p in parts if p.strip("*.")}


def select_entries(
    entries: Iterable[FileEntry],
    mode: FilterMode = FilterMode.ALL,
    text: str = "",
    include_hidden: bool = False,
    sort: SortMode = SortMode.NAME,
) -> list[FileEntry]:
    """筛选并排序。这个顺序就是预览表格的顺序，也是编号的顺序。"""
    chosen = [e for e in entries if include_hidden or not e.hidden]
    if mode == FilterMode.EXTENSION and (wanted := parse_extensions(text)):
        chosen = [e for e in chosen if split_name(e.name)[1].lower() in wanted]
    elif mode == FilterMode.KEYWORD and (keyword := text.strip().casefold()):
        chosen = [e for e in chosen if keyword in e.name.casefold()]
    chosen.sort(key=lambda e: (natural_key(e.folder), natural_key(e.name)))
    if sort != SortMode.NAME:
        chosen.sort(key=lambda e: e.modified or 0, reverse=sort == SortMode.NEWEST)
    return chosen
