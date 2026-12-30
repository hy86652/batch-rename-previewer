"""文件名的拆分、比较与合法性检查（按 Windows 规则）。"""

from __future__ import annotations

import os
import re

from ..i18n import Text, t

INVALID_CHARS = '<>:"/\\|?*'
MAX_NAME_UNITS = 255
MAX_PATH_UNITS = 259

_RESERVED = (
    {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    | {f"COM{d}" for d in "123456789¹²³"}
    | {f"LPT{d}" for d in "123456789¹²³"}
)


def split_name(name: str) -> tuple[str, str]:
    """拆成（主名, 扩展名）。扩展名带点；没有扩展名时为空串。

    以点开头的名称（如 .gitignore）整体算主名；archive.tar.gz 的扩展名是 .gz。
    """
    stem, ext = os.path.splitext(name)
    if ext == ".":
        return name, ""
    return stem, ext


def name_key(name: str) -> str:
    """Windows 判断“是否同名”时用的键：逐字符转大写，长度不变。"""
    if name.isascii():
        return name.upper()
    return "".join(_upcase(c) for c in name)


def _upcase(char: str) -> str:
    for candidate in (char.upper(), char.title()):
        if len(candidate) == 1:
            return candidate
    return char


def utf16_length(text: str) -> int:
    return len(text) + sum(1 for c in text if ord(c) > 0xFFFF)


def name_problem(name: str) -> Text | None:
    """返回名称不合法的原因（给普通用户看的句子），合法则返回 None。"""
    if not name.strip():
        return t("name.empty")
    bad = [c for c in dict.fromkeys(name) if c in INVALID_CHARS]
    if bad:
        return t("name.invalid", chars=" ".join(bad))
    if any(ord(c) < 32 for c in name):
        return t("name.control")
    if name[-1] in " .":
        return t("name.trailing")
    base = name.split(".")[0]
    if base.rstrip(" ").upper() in _RESERVED:
        return t("name.reserved", name=base)
    if utf16_length(name) > MAX_NAME_UNITS:
        return t("name.too_long", limit=MAX_NAME_UNITS)
    return None


def path_length_problem(folder: str, old_name: str, new_name: str) -> Text | None:
    """路径超过传统上限且比原来更长时阻止；原本就很长的文件仍允许改短。"""
    new_length = utf16_length(os.path.join(folder, new_name))
    if new_length > MAX_PATH_UNITS and new_length > utf16_length(os.path.join(folder, old_name)):
        return t("name.path_too_long", limit=MAX_PATH_UNITS)
    return None


def is_plain_name(name: str) -> bool:
    """只是一个名称，而不是路径。所有实际改名之前的最后一道防线。"""
    return bool(name) and name not in {".", ".."} and not re.search(r"[/\\\0]", name)


def natural_key(name: str) -> tuple[list[str | int], str]:
    """让 图2 排在 图10 前面。"""
    parts = re.split(r"(\d+)", name.casefold())
    return [int(p) if i % 2 else p for i, p in enumerate(parts)], name
