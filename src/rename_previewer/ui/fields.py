"""两种模式共用的选项。"""

from __future__ import annotations

from datetime import datetime

from ..core.rules import DATE_FORMATS, CaseStyle, DateSource, Position, Scope
from ..core.scanner import SortMode
from ..i18n import t

POSITIONS = ((t("field.start"), Position.START), (t("field.end"), Position.END))
SCOPES = (
    (t("scope.stem"), Scope.STEM),
    (t("scope.extension"), Scope.EXTENSION),
    (t("scope.full"), Scope.FULL),
)
CASES = (
    (t("case.lower"), CaseStyle.LOWER),
    (t("case.upper"), CaseStyle.UPPER),
    (t("case.title"), CaseStyle.TITLE),
    (t("case.sentence"), CaseStyle.SENTENCE),
)
SOURCES = (
    (t("date.modified"), DateSource.MODIFIED),
    (t("date.taken"), DateSource.TAKEN),
    (t("date.now"), DateSource.NOW),
)
REMOVALS = (
    (t("removal.text"), "text"),
    (t("removal.start"), "start"),
    (t("removal.end"), "end"),
    (t("removal.brackets"), "brackets"),
)
SORTS = (
    (t("sort.name"), SortMode.NAME),
    (t("sort.oldest"), SortMode.OLDEST),
    (t("sort.newest"), SortMode.NEWEST),
)

_EXAMPLE = datetime(2026, 3, 5, 14, 30, 15)


def date_formats() -> tuple[tuple[str, str], ...]:
    """用真实的例子代替 YYYY-MM-DD 这样的写法。"""
    return tuple((form(_EXAMPLE), key) for key, form in DATE_FORMATS.items())
