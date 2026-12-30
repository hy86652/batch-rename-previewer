"""中英文文本。

Text 只记住“哪句话、填什么”，显示时才变成文字，所以切换语言后，已经算好的预览和结果也会跟着变。
"""

from __future__ import annotations

from typing import Any

from .catalog import CATALOG

LANGUAGES = {"zh": "中文", "en": "English"}
_current = "zh"


def set_language(code: str) -> None:
    global _current
    if code not in LANGUAGES:
        raise ValueError(code)
    _current = code


def language() -> str:
    return _current


class Text:
    __slots__ = ("args", "key")

    def __init__(self, key: str, args: dict[str, Any]) -> None:
        self.key = key
        self.args = args

    def __str__(self) -> str:
        entry = CATALOG[self.key][_current == "en"]
        if isinstance(entry, tuple):  # 英文的（单数, 复数），由 n 决定
            entry = entry[self.args["n"] != 1]
        return entry.format(**self.args) if self.args else entry

    def __repr__(self) -> str:
        return f"Text({self.key!r}, {self.args!r})"


def t(key: str, **args: Any) -> Text:
    return Text(key, args)


def tr(key: str, **args: Any) -> str:
    return str(Text(key, args))
