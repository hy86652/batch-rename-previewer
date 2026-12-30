from __future__ import annotations

import os
from pathlib import Path

import pytest

from rename_previewer import i18n
from rename_previewer.core.history import HistoryStore
from rename_previewer.core.planner import Plan, build_plan
from rename_previewer.core.scanner import scan, select_entries


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path_factory, monkeypatch):
    """测试绝不能碰到真实的撤销记录。"""
    folder = tmp_path_factory.mktemp("data")
    monkeypatch.setenv("RENAME_PREVIEWER_DATA_DIR", str(folder))
    i18n.set_language("zh")
    return folder


@pytest.fixture
def store() -> HistoryStore:
    return HistoryStore()


@pytest.fixture
def folder(tmp_path) -> Path:
    path = tmp_path / "文件"
    path.mkdir()
    return path


def make(folder: Path, *names: str) -> None:
    """创建文件，内容就是原名，这样改名后能认出每个文件原来是谁。"""
    for name in names:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")


def contents(folder: Path) -> dict[str, str]:
    """{现在的名称: 原来的名称}"""
    return {
        str(p.relative_to(folder)).replace(os.sep, "/"): p.read_text(encoding="utf-8")
        for p in folder.rglob("*")
        if p.is_file()
    }


def plan_for(folder: Path, *rules, recursive: bool = False, **options) -> Plan:
    found = scan([str(folder)], recursive)
    return build_plan(select_entries(found.entries), rules, found.occupied, **options)
