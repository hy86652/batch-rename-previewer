import json

import pytest

from rename_previewer.core.recipes import RecipesDamaged, RecipeStore
from rename_previewer.core.rules import RULE_TYPES, AddDate, AddText, DateSource, Position, Scope


@pytest.fixture
def recipes(tmp_path):
    return RecipeStore(tmp_path / "子" / "recipes.json")


def test_every_rule_survives(recipes):
    rules = [kind(scope=Scope.FULL) for kind in RULE_TYPES]
    rules += [AddText(text="中文 & “引号”", position=Position.END, enabled=False)]
    rules += [AddDate(source=DateSource.TAKEN, format="YYYY-MM")]
    assert recipes.load() == {}
    recipes.save("我的", rules)
    recipes.save("另一个", [AddText(text="x")])
    loaded = recipes.load()
    assert loaded["我的"] == rules
    assert type(loaded["我的"][0].scope) is Scope
    recipes.delete("我的")
    assert list(recipes.load()) == ["另一个"]
    assert [p.name for p in recipes.path.parent.iterdir()] == ["recipes.json"]


def test_rules_turned_off_after_renaming_are_saved_as_usable(recipes):
    recipes.save("a", [AddText(text="x", enabled=False)])
    assert recipes.load() == {"a": [AddText(text="x")]}


@pytest.mark.parametrize(
    "content",
    [
        "{坏的",
        "[]",
        '{"a": 1}',
        '{"a": [{"type": "删除全部"}]}',
        '{"a": [{"type": "AddText", "text": 3}]}',
        '{"a": [{"type": "AddNumber", "digits": "3"}]}',
        '{"a": [{"type": "AddText", "position": "middle"}]}',
        '{"a": [{"type": "AddDate", "format": "%Y"}]}',
    ],
)
def test_damaged_file_is_never_overwritten(recipes, content):
    recipes.path.parent.mkdir()
    recipes.path.write_text(content, encoding="utf-8")
    for action in (recipes.load, lambda: recipes.save("b", []), lambda: recipes.delete("a")):
        with pytest.raises(RecipesDamaged):
            action()
    assert recipes.path.read_text(encoding="utf-8") == content


def test_only_rules_are_stored(recipes):
    recipes.save("a", [AddText(text="x")])
    (rule,) = json.loads(recipes.path.read_text(encoding="utf-8"))["a"]
    assert set(rule) == {"type", "text", "position", "scope", "enabled"}
