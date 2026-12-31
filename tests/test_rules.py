from datetime import datetime

import pytest

from rename_previewer.core.names import name_key, name_problem, natural_key, split_name
from rename_previewer.core.rules import (
    DATE_FORMATS,
    AddDate,
    AddNumber,
    AddText,
    CaseStyle,
    ChangeCase,
    DateSource,
    Position,
    RemoveBrackets,
    RemoveChars,
    ReplaceText,
    RuleContext,
    RuleError,
    Scope,
    SetName,
    apply_rules,
    needs_taken_time,
)

MOMENT = datetime(2026, 3, 5, 7, 8, 9)


def rename(name, *rules, **ctx):
    return "".join(apply_rules(name, rules, RuleContext(**ctx)))


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("a.txt", ("a", ".txt")),
        ("archive.tar.gz", ("archive.tar", ".gz")),
        (".gitignore", (".gitignore", "")),
        ("README", ("README", "")),
        ("结尾有点.", ("结尾有点.", "")),
    ],
)
def test_split_name(name, expected):
    assert split_name(name) == expected


def test_set_name():
    assert rename("IMG_01.jpg", SetName(text="旅行")) == "旅行.jpg"
    assert rename("IMG_01.jpg", SetName(text="")) == "IMG_01.jpg"
    numbered = AddNumber(digits=2, separator=" ", position=Position.END)
    assert rename("IMG_01.jpg", SetName(text="旅行"), numbered, index=1) == "旅行 02.jpg"


def test_add_text():
    assert rename("a.txt", AddText(text="新_")) == "新_a.txt"
    assert rename("a.txt", AddText(text="_旧", position=Position.END)) == "a_旧.txt"


def test_remove_chars():
    assert rename("IMG_01.jpg", RemoveChars(count=4)) == "01.jpg"
    assert rename("IMG_01.jpg", RemoveChars(count=3, position=Position.END)) == "IMG.jpg"
    assert rename("ab.jpg", RemoveChars(count=0, position=Position.END)) == "ab.jpg"
    assert rename("ab.jpg", RemoveChars(count=99, position=Position.END)) == ".jpg"


def test_replace_text():
    assert rename("a b c.txt", ReplaceText(find=" ", replacement="_")) == "a_b_c.txt"
    assert rename("Copy copy.txt", ReplaceText(find="copy", replacement="x")) == "x x.txt"
    case = ReplaceText(find="copy", replacement="x", match_case=True)
    assert rename("Copy copy.txt", case) == "Copy x.txt"
    assert rename("a.txt", ReplaceText(find="", replacement="x")) == "a.txt"


def test_replace_treats_special_characters_literally():
    assert rename("a(1)+.txt", ReplaceText(find="(1)+", replacement=r"\1")) == r"a\1.txt"


def test_number():
    assert rename("a.txt", AddNumber(start=8, digits=2, separator="-"), index=3) == "11-a.txt"
    assert rename("a.txt", AddNumber(position=Position.END), index=0) == "a_001.txt"
    # 位数不够时自动变长，不截断
    assert rename("a.txt", AddNumber(start=99, digits=2), index=1) == "100_a.txt"


def test_number_restart_per_folder():
    rule = AddNumber(restart_per_folder=True)
    assert rename("a.txt", rule, index=7, folder_index=1) == "002_a.txt"


@pytest.mark.parametrize(
    ("style", "expected"),
    [
        (CaseStyle.LOWER, "my don't file 2b.TXT"),
        (CaseStyle.UPPER, "MY DON'T FILE 2B.TXT"),
        (CaseStyle.TITLE, "My Don't File 2B.TXT"),
        (CaseStyle.SENTENCE, "My don't file 2b.TXT"),
    ],
)
def test_case(style, expected):
    assert rename("mY dOn't FILE 2b.TXT", ChangeCase(style=style)) == expected


def test_date():
    rule = AddDate(source=DateSource.MODIFIED)
    assert rename("a.txt", rule, modified=MOMENT) == "2026-03-05_a.txt"
    now = AddDate(source=DateSource.NOW, format="YYYYMMDD_HHmmss", position=Position.END)
    assert rename("a.txt", now, now=MOMENT) == "a_20260305_070809.txt"
    with pytest.raises(RuleError):
        rename("a.txt", rule, modified=None)


def test_every_date_format_is_a_valid_file_name():
    for form in DATE_FORMATS.values():
        assert name_problem(form(MOMENT)) is None
    assert DATE_FORMATS["YYYY年MM月DD日"](MOMENT) == "2026年03月05日"


def test_scope():
    upper = CaseStyle.UPPER
    assert rename("a.jpg", ChangeCase(style=upper, scope=Scope.EXTENSION)) == "a.JPG"
    assert rename("a.jpg", ChangeCase(style=upper, scope=Scope.FULL)) == "A.JPG"
    assert rename("a.jpg", AddText(text=".bak", position=Position.END, scope=Scope.FULL)) == (
        "a.jpg.bak"
    )
    assert rename("README", AddText(text="x", scope=Scope.EXTENSION)) == "README"
    assert rename("a.jpg", RemoveChars(count=3, scope=Scope.EXTENSION)) == "a"


def test_rules_run_in_order_and_disabled_rules_are_ignored():
    add, remove = AddText(text="XY"), RemoveChars(count=1)
    assert rename("ab.txt", add, remove) == "Yab.txt"
    assert rename("ab.txt", remove, add) == "XYb.txt"
    assert rename("ab.txt", AddText(text="XY", enabled=False), remove) == "b.txt"


@pytest.mark.parametrize(
    "name",
    [
        "",
        "  ",
        "a:b.txt",
        "a/b",
        "a\\b",
        "a?.txt",
        "a\tb",
        "a.",
        "a ",
        "con",
        "NUL.txt",
        "com1.a.b",
        "aux .txt",
        "字" * 256,
        "😀" * 128,
    ],
)
def test_invalid_names(name):
    assert name_problem(name)


@pytest.mark.parametrize("name", ["a", "con1.txt", "console.txt", "com10", "字" * 255, ".a", " a"])
def test_valid_names(name):
    assert name_problem(name) is None


def test_name_key():
    assert name_key("Ä文a.TXT") == name_key("ä文A.txt")
    assert name_key("straße") != name_key("strasse")


def test_natural_order():
    names = ["图10.jpg", "图2.jpg", "图1.jpg", "1.jpg", "a"]
    assert sorted(names, key=natural_key) == ["1.jpg", "a", "图1.jpg", "图2.jpg", "图10.jpg"]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("照片 (1)", "照片"),
        ("报告（终稿）【2】", "报告"),
        ("[字幕组] 第1集 [1080p]", "第1集"),
        ("a (b (c) d) e", "a e"),
        ("混用（1)", "混用"),
        ("没有括号", "没有括号"),
        ("只有一半 (1", "只有一半 (1"),
        (" 开头空格不动", " 开头空格不动"),
        ("(1)", ""),
    ],
)
def test_remove_brackets(before, after):
    assert RemoveBrackets().transform(before, RuleContext()) == after


def test_date_taken():
    rule = AddDate(source=DateSource.TAKEN)
    ctx = RuleContext(taken=datetime(2024, 5, 1), modified=datetime(2026, 1, 1))
    assert rule.transform("a", ctx) == "2024-05-01_a"
    with pytest.raises(RuleError, match="拍摄时间"):
        rule.transform("a", RuleContext(modified=datetime(2026, 1, 1)))
    assert needs_taken_time([rule])
    assert not needs_taken_time([AddDate(), AddDate(source=DateSource.TAKEN, enabled=False)])
