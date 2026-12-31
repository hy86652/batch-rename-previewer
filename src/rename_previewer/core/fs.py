"""接触磁盘的最底层操作。整个程序只有 rename_no_replace 会改动用户的文件。"""

from __future__ import annotations

import errno
import os
import sys

from .names import is_plain_name


def system_path(path: str) -> str:
    r"""Windows 上加 \\?\ 前缀，使超长路径、以点或空格结尾的旧文件名也能被正确处理。"""
    if sys.platform != "win32" or path.startswith("\\\\?\\"):
        return path
    path = os.path.abspath(path)
    if path.startswith("\\\\"):
        return "\\\\?\\UNC\\" + path[2:]
    return "\\\\?\\" + path


def item_path(folder: str, name: str) -> str:
    # 先处理文件夹再拼接：abspath 会吃掉文件名结尾的点和空格
    return os.path.join(system_path(folder), name)


def list_names(folder: str) -> set[str]:
    """文件夹里的所有名称，包括子文件夹、隐藏文件——它们都会占用名称。"""
    return set(os.listdir(system_path(folder)))


def rename_no_replace(folder: str, old: str, new: str) -> None:
    """在同一文件夹内改名；目标已存在时抛出错误，绝不覆盖。"""
    if not (is_plain_name(old) and is_plain_name(new)):
        raise OSError(errno.EINVAL, "not a plain name")
    source, target = item_path(folder, old), item_path(folder, new)
    if sys.platform != "win32" and os.path.lexists(target) and not os.path.samefile(source, target):
        # Windows 的 os.rename 自带“不覆盖”；其他系统会静默覆盖，需要先查
        raise FileExistsError(errno.EEXIST, "target exists", target)
    os.rename(source, target)
