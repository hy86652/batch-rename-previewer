import re
import string
from pathlib import Path

import pytest

import rename_previewer
from rename_previewer import i18n
from rename_previewer.catalog import CATALOG
from rename_previewer.i18n import t, tr
from rename_previewer.settings import Settings

SOURCE = Path(rename_previewer.__file__).parent


def fields(text):
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


@pytest.mark.parametrize("key", CATALOG)
def test_both_languages_are_complete(key):
    chinese, english = CATALOG[key]
    forms = english if isinstance(english, tuple) else (english,)
    assert chinese.strip() and all(form.strip() for form in forms)
    # 复数形式要用到的信息必须与中文一致；单数可以省略 n
    assert fields(forms[-1]) == fields(chinese)
    assert fields(forms[0]) | {"n"} == fields(chinese) | {"n"}
    if key != "language.tip":
        assert not re.search(r"[\u4e00-\u9fff]", "".join(forms))


def test_every_key_in_the_code_exists_and_every_text_is_used():
    code = "\n".join(p.read_text("utf-8") for p in SOURCE.rglob("*.py") if p.name != "catalog.py")
    prefixes = {key.split(".")[0] for key in CATALOG}
    used = {
        key
        for key in re.findall(r"""["']([a-z]+\.[a-z_]+)["']""", code)
        if key.split(".")[0] in prefixes
    }
    dynamic = ("status.", "task.", "field.")  # 由变量拼出来的键
    assert used - set(CATALOG) - {"settings.json", "running.lock"} == set()
    assert {k for k in CATALOG if k not in used and not k.startswith(dynamic)} == {
        "app.name"
    } - used


def test_no_chinese_text_outside_the_catalog():
    for path in (SOURCE / "core").glob("*.py"):
        code = re.sub(r'""".*?"""|#.*', "", path.read_text("utf-8"), flags=re.S)
        found = {c for c in re.findall(r"[\u4e00-\u9fff]", code)}
        assert found <= set("年月日"), path.name  # 日期格式里的年月日除外


def test_text_follows_the_current_language():
    text = t("run.changed", reason=t("plan.occupied"))
    assert "同名" in str(text)
    i18n.set_language("en")
    assert "same" not in str(text) and "already has an item" in str(text)
    assert tr("action.rename", n=1) == "Rename 1 file"
    assert tr("action.rename", n=2) == "Rename 2 files"


def test_settings_survive_and_tolerate_damage(tmp_path):
    path = tmp_path / "子" / "settings.json"
    settings = Settings(path, "en")
    assert (settings.language, settings.mode) == ("en", "simple")
    settings.language, settings.mode = "zh", "advanced"
    settings.save()
    assert (Settings(path, "en").language, Settings(path).mode) == ("zh", "advanced")
    for bad in ("{坏的", "[]", '{"language": "xx", "mode": 3}'):
        path.write_text(bad, encoding="utf-8")
        assert (Settings(path, "en").language, Settings(path).mode) == ("en", "simple")
