"""读取照片里记录的拍摄时间（EXIF）。只读文件开头的少量信息，不改动文件。

支持 JPEG、HEIC/HEIF/AVIF，以及 TIFF 和以它为基础的相机原始格式。
"""

from __future__ import annotations

import os
import re
import struct
from collections.abc import Iterator
from datetime import datetime
from typing import BinaryIO

from .fs import item_path
from .names import split_name

EXTENSIONS = {
    ".jpg", ".jpeg", ".jpe", ".heic", ".heif", ".hif", ".avif",
    ".tif", ".tiff", ".dng", ".nef", ".cr2", ".arw", ".pef",
}  # fmt: skip
# 内容只在云端的文件：一读取就会触发下载，所以不碰
_ONLINE_ONLY = 0x1000 | 0x40000 | 0x400000
_MAX_META = 16 * 1024 * 1024
_EXIF_IFD, _ORIGINAL, _DIGITIZED = 0x8769, 0x9003, 0x9004


def taken_time(folder: str, name: str) -> datetime | None:
    """拍摄时的当地时间；不是照片、没有记录或读不出来时返回 None。"""
    if split_name(name)[1].lower() not in EXTENSIONS:
        return None
    path = item_path(folder, name)
    try:
        if getattr(os.stat(path), "st_file_attributes", 0) & _ONLINE_ONLY:
            return None
        with open(path, "rb") as file:
            base = _find_exif(file)
            return None if base is None else _read_time(file, base)
    except (OSError, ValueError, KeyError, OverflowError, struct.error):
        return None  # 文件损坏或打不开，等同于没有记录


def _read(file: BinaryIO, size: int, at: int | None = None) -> bytes:
    if at is not None:
        file.seek(at)
    data = file.read(size)
    if len(data) != size:
        raise ValueError("unexpected end of file")
    return data


def _find_exif(file: BinaryIO) -> int | None:
    """EXIF 数据（TIFF 结构）在文件中的起点。"""
    head = _read(file, 12)
    if head[:4] in (b"II*\0", b"MM\0*"):
        return 0
    if head[:2] == b"\xff\xd8":
        return _find_in_jpeg(file)
    if head[4:8] == b"ftyp":
        return _find_in_heif(file)
    return None


def _find_in_jpeg(file: BinaryIO) -> int | None:
    at = 2
    while True:
        mark, kind, size = struct.unpack(">BBH", _read(file, 4, at))
        if mark != 0xFF or kind in (0xD9, 0xDA):  # 图像数据开始，后面不会再有
            return None
        if kind == 0xFF:  # 填充字节
            at += 1
            continue
        if kind == 0xE1 and size >= 8 and _read(file, 6) == b"Exif\0\0":
            return at + 10
        at += 2 + size


def _boxes(data: bytes, at: int) -> Iterator[tuple[bytes, bytes]]:
    while at + 8 <= len(data):
        size, kind = struct.unpack_from(">I4s", data, at)
        head = 8
        if size == 1:
            size, head = struct.unpack_from(">Q", data, at + 8)[0], 16
        elif size == 0:
            size = len(data) - at
        if size < head:
            raise ValueError("bad box")
        yield kind, data[at + head : at + size]
        at += size


def _find_in_heif(file: BinaryIO) -> int | None:
    at = 0
    while True:
        size, kind = struct.unpack(">I4s", _read(file, 8, at))
        head = 8
        if size == 1:
            size, head = struct.unpack(">Q", _read(file, 8))[0], 16
        if kind == b"meta":
            break
        if size < head:
            return None
        at += size
    if not head <= size <= _MAX_META:
        return None
    parts = dict(_boxes(_read(file, size - head), 4))
    item = _exif_item(parts.get(b"iinf", b""))
    start = None if item is None else _item_offset(parts.get(b"iloc", b""), item)
    if start is None:
        return None
    return start + 4 + struct.unpack(">I", _read(file, 4, start))[0]


def _exif_item(info: bytes) -> int | None:
    if not info:
        return None
    for kind, body in _boxes(info, 6 if info[0] == 0 else 8):
        if kind == b"infe" and body[0] in (2, 3):
            number, _, item_type = struct.unpack_from(">HH4s" if body[0] == 2 else ">IH4s", body, 4)
            if item_type == b"Exif":
                return number
    return None


def _item_offset(table: bytes, wanted: int) -> int | None:
    if not table:
        return None
    version = table[0]
    at = 4

    def number(size: int) -> int:
        nonlocal at
        if at + size > len(table):
            raise ValueError("bad item table")
        at += size
        return int.from_bytes(table[at - size : at], "big")

    sizes = number(2)
    offset_size, length_size, base_size, index_size = (sizes >> s & 15 for s in (12, 8, 4, 0))
    wide = 4 if version == 2 else 2
    for _ in range(number(wide)):
        item = number(wide)
        method = number(2) & 15 if version else 0
        number(2)
        base = number(base_size)
        extents = []
        for _ in range(number(2)):
            if version:
                number(index_size)
            extents.append(number(offset_size))
            number(length_size)
        if item == wanted:
            return base + extents[0] if method == 0 and extents else None
    return None


def _read_time(file: BinaryIO, base: int) -> datetime | None:
    order = {b"II*\0": "<", b"MM\0*": ">"}[bytes(_read(file, 4, base))]
    main = _directory(file, base, order, struct.unpack(order + "I", _read(file, 4))[0])
    if _EXIF_IFD not in main:
        return None
    details = _directory(file, base, order, struct.unpack(order + "I", main[_EXIF_IFD][1])[0])
    for tag in (_ORIGINAL, _DIGITIZED):
        if tag in details:
            count, value = details[tag]
            if count >= 19:
                text = _read(file, 19, base + struct.unpack(order + "I", value)[0])
                if moment := _parse(text):
                    return moment
    return None


def _directory(file: BinaryIO, base: int, order: str, at: int) -> dict[int, tuple[int, bytes]]:
    count = struct.unpack(order + "H", _read(file, 2, base + at))[0]
    entries = struct.iter_unpack(order + "HHI4s", _read(file, 12 * count))
    return {tag: (length, value) for tag, _, length, value in entries}


def _parse(text: bytes) -> datetime | None:
    match = re.fullmatch(rb"(\d{4}):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)", text)
    try:
        return datetime(*map(int, match.groups())) if match else None
    except ValueError:  # 相机没有设置时间时会写成 0000:00:00
        return None
