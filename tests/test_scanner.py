import ctypes
import os
import subprocess
import sys

import pytest

from conftest import make
from rename_previewer.core.scanner import (
    FileEntry,
    FilterMode,
    ScanCancelled,
    SortMode,
    parse_extensions,
    scan,
    select_entries,
)

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="仅 Windows")


def test_subfolders_are_off_by_default(folder):
    make(folder, "a.txt", "子/b.txt", "子/孙/c.txt")
    assert [e.name for e in scan([str(folder)]).entries] == ["a.txt"]
    assert {e.name for e in scan([str(folder)], True).entries} == {"a.txt", "b.txt", "c.txt"}


def test_folder_names_count_as_occupied(folder):
    make(folder, "a.txt", "子/b.txt")
    found = scan([str(folder)])
    assert found.occupied == {str(folder): {"a.txt", "子"}}


def test_missing_folder_raises(folder):
    with pytest.raises(OSError):
        scan([str(folder / "不存在")])


def test_cancel(folder):
    make(folder, "a.txt")
    with pytest.raises(ScanCancelled):
        scan([str(folder)], should_stop=lambda: True)


@windows_only
def test_junctions_are_not_followed(folder):
    make(folder, "a.txt", "子/b.txt")
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(folder / "子" / "绕圈"), str(folder)],
        check=True,
        capture_output=True,
    )
    assert len(scan([str(folder)], True).entries) == 2


@windows_only
def test_hidden_files(folder):
    make(folder, "a.txt", "隐藏.txt")
    assert ctypes.windll.kernel32.SetFileAttributesW(str(folder / "隐藏.txt"), 2)
    entries = scan([str(folder)]).entries
    assert [e.name for e in select_entries(entries)] == ["a.txt"]
    assert len(select_entries(entries, include_hidden=True)) == 2


def test_filters():
    entries = [FileEntry("d", n, 0) for n in ("b.JPG", "a.png", "照片jpg.txt", "Note.md")]

    def names(mode, text):
        return [e.name for e in select_entries(entries, mode, text)]

    assert names(FilterMode.EXTENSION, "jpg，.png") == ["a.png", "b.JPG"]
    assert names(FilterMode.KEYWORD, "JPG") == ["b.JPG", "照片jpg.txt"]
    assert names(FilterMode.KEYWORD, "没有") == []
    assert len(names(FilterMode.EXTENSION, "  ")) == 4
    assert parse_extensions("*.jpg; PNG、.gif") == {".jpg", ".png", ".gif"}


def test_sorting(folder):
    make(folder, "a10.txt", "a2.txt", "z.txt")
    os.utime(folder / "z.txt", (1000, 1000))
    os.utime(folder / "a2.txt", (3000, 3000))
    os.utime(folder / "a10.txt", (2000, 2000))
    entries = scan([str(folder)]).entries

    def names(sort):
        return [e.name for e in select_entries(entries, sort=sort)]

    assert names(SortMode.NAME) == ["a2.txt", "a10.txt", "z.txt"]
    assert names(SortMode.OLDEST) == ["z.txt", "a10.txt", "a2.txt"]
    assert names(SortMode.NEWEST) == ["a2.txt", "a10.txt", "z.txt"]


def test_picked_files_only(folder):
    make(folder, "a.txt", "b.txt", "c.txt", "子/d.txt")
    found = scan([str(folder / "a.txt"), str(folder / "子" / "d.txt")])
    assert {e.name for e in found.entries} == {"a.txt", "d.txt"}
    # 没被选中的文件仍然占用名称
    assert "b.txt" in found.occupied[str(folder)]
    assert found.root == ""
    assert scan([str(folder / "a.txt")]).root == str(folder)


def test_files_and_folders_together_are_not_listed_twice(folder):
    make(folder, "a.txt", "子/b.txt")
    found = scan([str(folder / "子"), str(folder / "子" / "b.txt"), str(folder / "a.txt")])
    assert sorted(e.name for e in found.entries) == ["a.txt", "b.txt"]


def test_one_missing_source_does_not_stop_the_others(folder):
    make(folder, "a.txt")
    found = scan([str(folder), str(folder / "不存在")])
    assert len(found.entries) == 1
    assert found.problems[0][0] == str(folder / "不存在")


def test_subfolders_are_reported(folder):
    make(folder, "a.txt")
    assert not scan([str(folder)]).has_subfolders
    make(folder, "子/b.txt")
    assert scan([str(folder)]).has_subfolders
