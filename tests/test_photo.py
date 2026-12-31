"""拍摄时间的读取。图片只含必要的结构，不含图像数据。"""

import struct
from datetime import datetime

import pytest

from rename_previewer.core import photo
from rename_previewer.core.photo import taken_time

MOMENT = datetime(2024, 5, 1, 12, 30, 15)


def tiff(text=b"2024:05:01 12:30:15\0", order="<", tag=0x9003):
    """文件头 → 主目录（指向 EXIF 目录）→ EXIF 目录（指向时间文字）。"""
    mark = b"II*\0" if order == "<" else b"MM\0*"
    main = struct.pack(order + "HHHII", 1, 0x8769, 4, 1, 26) + bytes(4)
    details = struct.pack(order + "HHHII", 1, tag, 2, len(text), 44) + bytes(4)
    return mark + struct.pack(order + "I", 8) + main + details + text


def jpeg(exif):
    segment = b"Exif\0\0" + exif
    return (
        b"\xff\xd8\xff\xe0\x00\x10" + b"JFIF\0" + bytes(9)
        + b"\xff\xe1" + struct.pack(">H", len(segment) + 2) + segment
        + b"\xff\xda\x00\x02"
    )  # fmt: skip


def box(kind, body):
    return struct.pack(">I4s", len(body) + 8, kind) + body


def heic(exif, version=1):
    data = struct.pack(">I", 6) + b"Exif\0\0" + exif
    infe = box(b"infe", b"\x02\0\0\0" + struct.pack(">HH4s", 7, 0, b"Exif") + b"\0")
    iinf = box(b"iinf", bytes(4) + struct.pack(">H", 1) + infe)

    def build(offset):
        method = struct.pack(">H", 0) if version else b""
        entry = struct.pack(">H", 7) + method + struct.pack(">HHII", 0, 1, offset, len(data))
        iloc = box(b"iloc", bytes([version, 0, 0, 0, 0x44, 0, 0, 1]) + entry)
        meta = box(b"meta", bytes(4) + iinf + iloc)
        return box(b"ftyp", b"heic" + bytes(4) + b"mif1heic") + meta + b"\0\0\0\0mdat"

    return build(len(build(0))) + data


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("a.jpg", jpeg(tiff())),
        ("b.JPEG", jpeg(tiff(order=">"))),
        ("c.heic", heic(tiff())),
        ("d.heic", heic(tiff(order=">"), version=0)),
        ("e.dng", tiff()),
        ("f.jpg", jpeg(tiff(tag=0x9004))),
    ],
)
def test_reads_the_date_taken(folder, name, data):
    path = folder / name
    path.write_bytes(data)
    before = path.stat().st_mtime_ns
    assert taken_time(str(folder), name) == MOMENT
    assert (path.read_bytes(), path.stat().st_mtime_ns) == (data, before)


@pytest.mark.parametrize("text", [b"0000:00:00 00:00:00\0", b"2024:13:01 12:30:15\0", b"x\0"])
def test_unset_or_invalid_dates_are_ignored(folder, text):
    (folder / "a.jpg").write_bytes(jpeg(tiff(text)))
    assert taken_time(str(folder), "a.jpg") is None


@pytest.mark.parametrize("build", [jpeg, heic, lambda exif: exif])
def test_damaged_photos_never_raise(folder, build):
    """截断或任意一个字节出错时，只能是读不到或读到别的合法时间。"""
    data = build(tiff())
    path = folder / "a.jpg"
    broken = [data[:size] for size in range(len(data))]
    broken += [
        data[:i] + bytes([value]) + data[i + 1 :] for i in range(len(data)) for value in (0, 255)
    ]
    for content in broken:
        path.write_bytes(content)
        assert isinstance(taken_time(str(folder), "a.jpg"), datetime | None)


def test_missing_and_non_photo_files(folder):
    (folder / "a.txt").write_bytes(tiff())
    assert taken_time(str(folder), "a.txt") is None
    assert taken_time(str(folder), "没有.jpg") is None


def test_online_only_files_are_never_opened(folder, monkeypatch):
    (folder / "a.jpg").write_bytes(jpeg(tiff()))

    class Info:
        st_file_attributes = 0x400000

    monkeypatch.setattr(photo.os, "stat", lambda path: Info)
    monkeypatch.setattr("builtins.open", lambda *a: pytest.fail("不应打开"))
    assert taken_time(str(folder), "a.jpg") is None
