"""改名规则。每条规则都是纯函数式的：输入文字，输出文字，不接触磁盘。"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import ClassVar

from ..i18n import Text, t, tr
from .names import split_name


class Scope(StrEnum):
    STEM = "stem"
    EXTENSION = "extension"
    FULL = "full"


class Position(StrEnum):
    START = "start"
    END = "end"


class CaseStyle(StrEnum):
    LOWER = "lower"
    UPPER = "upper"
    TITLE = "title"
    SENTENCE = "sentence"


class DateSource(StrEnum):
    MODIFIED = "modified"
    TAKEN = "taken"
    NOW = "now"


# 手工格式化而不用 strftime：Windows 上 strftime 处理中文受系统区域设置影响。
DATE_FORMATS: dict[str, Callable[[datetime], str]] = {
    "YYYY-MM-DD": lambda d: f"{d.year:04}-{d.month:02}-{d.day:02}",
    "YYYYMMDD": lambda d: f"{d.year:04}{d.month:02}{d.day:02}",
    "YYYY年MM月DD日": lambda d: f"{d.year:04}年{d.month:02}月{d.day:02}日",
    "YYYY-MM": lambda d: f"{d.year:04}-{d.month:02}",
    "YYYY-MM-DD_HH-mm": lambda d: f"{d.year:04}-{d.month:02}-{d.day:02}_{d.hour:02}-{d.minute:02}",
    "YYYYMMDD_HHmmss": lambda d: (
        f"{d.year:04}{d.month:02}{d.day:02}_{d.hour:02}{d.minute:02}{d.second:02}"
    ),
    "HH-mm-ss": lambda d: f"{d.hour:02}-{d.minute:02}-{d.second:02}",
}


class RuleError(Exception):
    """规则无法应用到某个文件；消息可直接展示给用户。"""


@dataclass(frozen=True, slots=True)
class RuleContext:
    """计算一个文件的新名称时，规则可能用到的信息。"""

    index: int = 0  # 在整批中的顺序，从 0 开始
    folder_index: int = 0  # 在所在文件夹中的顺序，从 0 开始
    modified: datetime | None = None
    taken: datetime | None = None  # 照片的拍摄时间
    now: datetime | None = None


@dataclass(frozen=True, kw_only=True)
class Rule:
    title: ClassVar[Text]

    scope: Scope = Scope.STEM
    enabled: bool = True

    def transform(self, text: str, ctx: RuleContext) -> str:
        raise NotImplementedError

    def hint(self) -> Text | None:
        """规则还没填完整、因此不会起作用时的提示。"""
        return None


def _attach(text: str, addition: str, position: Position) -> str:
    return addition + text if position == Position.START else text + addition


@dataclass(frozen=True, kw_only=True)
class SetName(Rule):
    """丢掉原来的名称，全部换成同一个。通常与编号一起使用。"""

    title: ClassVar[Text] = t("rule.set_name")

    text: str = ""

    def transform(self, text: str, ctx: RuleContext) -> str:
        return self.text or text

    def hint(self) -> Text | None:
        return None if self.text else t("hint.set_name")


@dataclass(frozen=True, kw_only=True)
class AddText(Rule):
    title: ClassVar[Text] = t("rule.add_text")

    text: str = ""
    position: Position = Position.START

    def transform(self, text: str, ctx: RuleContext) -> str:
        return _attach(text, self.text, self.position)

    def hint(self) -> Text | None:
        return None if self.text else t("hint.add_text")


@dataclass(frozen=True, kw_only=True)
class RemoveChars(Rule):
    title: ClassVar[Text] = t("rule.remove_chars")

    count: int = 1
    position: Position = Position.START

    def transform(self, text: str, ctx: RuleContext) -> str:
        if self.count <= 0:
            return text
        if self.position == Position.START:
            return text[self.count :]
        return text[: max(0, len(text) - self.count)]

    def hint(self) -> Text | None:
        return None if self.count > 0 else t("hint.remove_chars")


# 半角与全角混用很常见，所以左右不要求一致
_BRACKETS = re.compile(r"\s*(?:[(（][^()（）]*[)）]|[\[【][^\[\]【】]*[\]】])")


@dataclass(frozen=True, kw_only=True)
class RemoveBrackets(Rule):
    """删掉括号和里面的内容，如“照片 (1)”变成“照片”。"""

    title: ClassVar[Text] = t("rule.remove_brackets")

    def transform(self, text: str, ctx: RuleContext) -> str:
        count = 1
        while count:  # 括号里还有括号时，从里往外逐层删除
            text, count = _BRACKETS.subn("", text)
            if count:
                text = text.strip()
        return text


@dataclass(frozen=True, kw_only=True)
class ReplaceText(Rule):
    title: ClassVar[Text] = t("rule.replace_text")

    find: str = ""
    replacement: str = ""
    match_case: bool = False

    def transform(self, text: str, ctx: RuleContext) -> str:
        if not self.find:
            return text
        if self.match_case:
            return text.replace(self.find, self.replacement)
        # 用函数作替换值，避免用户输入的反斜杠被当成正则语法
        return re.sub(re.escape(self.find), lambda _: self.replacement, text, flags=re.IGNORECASE)

    def hint(self) -> Text | None:
        return None if self.find else t("hint.replace_text")


@dataclass(frozen=True, kw_only=True)
class AddNumber(Rule):
    title: ClassVar[Text] = t("rule.add_number")

    start: int = 1
    digits: int = 3
    separator: str = "_"
    position: Position = Position.START
    restart_per_folder: bool = False

    def transform(self, text: str, ctx: RuleContext) -> str:
        index = ctx.folder_index if self.restart_per_folder else ctx.index
        number = f"{self.start + index:0{self.digits}d}"
        if self.position == Position.START:
            return f"{number}{self.separator}{text}"
        return f"{text}{self.separator}{number}"


# 单词 = 连续字母，允许中间的撇号，这样 don't 不会变成 Don'T
_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")


@dataclass(frozen=True, kw_only=True)
class ChangeCase(Rule):
    title: ClassVar[Text] = t("rule.change_case")

    style: CaseStyle = CaseStyle.LOWER

    def transform(self, text: str, ctx: RuleContext) -> str:
        if self.style == CaseStyle.LOWER:
            return text.lower()
        if self.style == CaseStyle.UPPER:
            return text.upper()
        limit = 1 if self.style == CaseStyle.SENTENCE else 0
        return _WORD.sub(lambda m: m[0][0].upper() + m[0][1:], text.lower(), count=limit)


@dataclass(frozen=True, kw_only=True)
class AddDate(Rule):
    title: ClassVar[Text] = t("rule.add_date")

    source: DateSource = DateSource.MODIFIED
    format: str = "YYYY-MM-DD"
    separator: str = "_"
    position: Position = Position.START

    def transform(self, text: str, ctx: RuleContext) -> str:
        moment = getattr(ctx, self.source.value)
        if moment is None:
            taken = self.source == DateSource.TAKEN
            raise RuleError(t("plan.no_taken_time" if taken else "plan.no_modified_time"))
        stamp = DATE_FORMATS[self.format](moment)
        if self.position == Position.START:
            return f"{stamp}{self.separator}{text}"
        return f"{text}{self.separator}{stamp}"


RULE_TYPES: tuple[type[Rule], ...] = (
    SetName,
    AddText,
    RemoveChars,
    RemoveBrackets,
    ReplaceText,
    AddNumber,
    ChangeCase,
    AddDate,
)


def presets() -> tuple[tuple[Text, Rule], ...]:
    return (
        (t("preset.prefix"), AddText(text=tr("preset.prefix_text"))),
        (t("preset.spaces"), ReplaceText(find=" ", replacement="_")),
        (t("preset.number"), AddNumber()),
        (t("preset.lower"), ChangeCase(style=CaseStyle.LOWER)),
        (t("preset.date"), AddDate()),
        (t("preset.taken"), AddDate(source=DateSource.TAKEN)),
        (t("preset.brackets"), RemoveBrackets()),
    )


def needs_taken_time(rules: Iterable[Rule]) -> bool:
    return any(
        rule.enabled and isinstance(rule, AddDate) and rule.source == DateSource.TAKEN
        for rule in rules
    )


def apply_rules(name: str, rules: Iterable[Rule], ctx: RuleContext) -> tuple[str, str]:
    """依次应用规则，返回新的（主名, 扩展名）。"""
    stem, ext = split_name(name)
    for rule in rules:
        if not rule.enabled:
            continue
        if rule.scope == Scope.STEM:
            stem = rule.transform(stem, ctx)
        elif rule.scope == Scope.EXTENSION:
            if ext:  # 没有扩展名的文件不受影响
                body = rule.transform(ext[1:], ctx)
                ext = f".{body}" if body else ""
        else:
            stem, ext = split_name(rule.transform(stem + ext, ctx))
    return stem, ext
