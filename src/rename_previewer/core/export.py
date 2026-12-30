"""导出 CSV。"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Sequence

from ..i18n import tr

COLUMNS = ("column.old", "column.new", "column.folder", "column.status", "column.message")


def _safe_cell(text: str) -> str:
    # 以这些字符开头的文字会被 Excel 当成公式执行，前面加单引号使其保持为文字
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def write_csv(path: str, rows: Iterable[Sequence[str]]) -> None:
    # utf-8-sig：让 Excel 正确识别中文
    with open(path, "w", encoding="utf-8-sig", errors="backslashreplace", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([tr(key) for key in COLUMNS])
        writer.writerows([_safe_cell(cell) for cell in row] for row in rows)
